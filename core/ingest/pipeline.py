"""Import pipeline: parsed rows (with names) -> core.identity swaps names for publisher_id -> coverage.db.

This is the only import code allowed to use core.identity (allow-list in pyproject.toml). Nothing written to
coverage.db, the log or the returned preview holds a name.

Two steps (brief section 4, import rules):
- preview_import runs the whole import inside one transaction, measures what would change, then rolls back.
  identity.db is opened read-only; people not known yet get temporary IDs that never leave the transaction.
- apply_import runs the same import and commits; new people get IDs in identity.db; the imported files are deleted.

History and status are full snapshots and replace what is stored (a history missing many stored rows is refused).
A groups page is compared with the open membership rows. Schedule days accumulate in schedule_days and day_leaders
is rebuilt from them each time. A source with no changes still gets a data_loads row, so "data as of" moves on.
valid_to is inclusive: the last day a row holds.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import groupby
from pathlib import Path

from core.db import open_coverage
from core.identity import IdentityStore, open_identity, open_identity_readonly
from core.ingest.common import FormatError
from core.ingest.decisions import problem_key
from core.ingest.detect import LABELS, detect_kind
from core.ingest.groups_html import parse_group_roles
from core.ingest.history import parse_history
from core.ingest.history_checks import RED, find_handovers, find_problems
from core.ingest.schedule import parse_schedule
from core.ingest.status import StatusExport, parse_status
from core.logs import add_file_log, get_logger
from core.text import normalise_name

# Real wording (inspect, 9 December 2026): "City: Drayton (Parker St.)", "Rural: Nobby to Clifton". Type before the
# colon, place before the brackets. The demo's older form "City - Drayton 12" still reads.
_MAP_NAME = re.compile(r"^(City|SemiRural|Township|Rural)\s*[:\-]\s*(.+?)(?:\s*\([^)]*\)|\s+\d+)?\s*$")


def map_place(name: str) -> tuple[str | None, str | None]:
    """(locality_type, place) from a map name, or (None, None) when it does not follow the pattern."""
    match = _MAP_NAME.match(" ".join(name.split()))
    return (match.group(1), match.group(2)) if match else (None, None)


REMOVED_LIMIT = (10, 0.05)  # refuse a history missing more than max(10, 5%) of the stored rows


class ImportRefused(RuntimeError):
    """A name-free reason the import cannot go ahead."""


@dataclass
class SourceChange:
    """What one source changes. counts are changes; facts are for information."""

    kind: str
    files: list[str]
    as_of: date
    counts: dict[str, int]
    facts: dict[str, int] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return LABELS[self.kind]

    @property
    def changed(self) -> bool:
        return any(self.counts.values())


@dataclass
class ImportPreview:
    """Name-free: safe to show, print or log."""

    sources: list[SourceChange] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    unmatched_names: int = 0
    unmatched_rows: int = 0
    history_problems: int = 0  # red: rows not used until fixed in Deckhand
    history_assumed: int = 0  # yellow: rows used with an assumption
    pending: int = 0
    new_people: int = 0
    moved_back: int = 0  # people marked Moved who are on the groups page or a schedule again
    applied: bool = False
    deleted: list[str] = field(default_factory=list)
    cleared: list[str] = field(default_factory=list)  # other inbox files sent to the Recycle Bin after

    @property
    def changed(self) -> bool:
        return any(s.changed for s in self.sources)

    def source(self, kind: str) -> SourceChange | None:
        return next((s for s in self.sources if s.kind == kind), None)

    def summary_text(self) -> str:
        """Counts only, no names or file contents: safe to paste to Claude."""
        lines = [f"import {'applied' if self.applied else 'preview'}:"]
        for s in self.sources:
            counts = ", ".join(f"{k} {v}" for k, v in s.counts.items())
            facts = ", ".join(f"{k} {v}" for k, v in s.facts.items())
            lines.append(f"  {s.kind} (as of {s.as_of.isoformat()}, {len(s.files)} file(s)): {counts}; {facts}")
        lines.append(f"  history problems: {self.history_problems} red, {self.history_assumed} yellow")
        lines.append(f"  unmatched history names: {self.unmatched_names} ({self.unmatched_rows} rows)")
        lines.append(f"  pending maps: {self.pending}; new people: {self.new_people}; moved back: {self.moved_back}")
        lines.append(f"  inbox: {len(self.deleted)} imported file(s) deleted, {len(self.cleared)} other(s) to the bin")
        return "\n".join(lines)


@dataclass(frozen=True)
class InboxFiles:
    history: Path | None = None
    status: Path | None = None
    groups: Path | None = None
    schedules: tuple[Path, ...] = ()

    def paths(self) -> list[Path]:
        return [p for p in (self.history, self.status, self.groups) if p] + list(self.schedules)


def find_exports(folder: Path, use: list[str] | None = None) -> tuple[InboxFiles, list[str], list[str]]:
    """Sort the inbox (or only the files named in `use`) by content. Returns (files, blocked, notes); messages hold
    file names only."""
    found: dict[str, list[Path]] = defaultdict(list)
    blocked, notes = [], []
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            if path.is_file() and (use is None or path.name in use):
                kind = detect_kind(path)
                if kind:
                    found[kind].append(path)
                else:
                    notes.append(f"{path.name} is not an export; it stays in the inbox.")
    for kind in ("history", "status", "groups"):
        if len(found[kind]) > 1:
            blocked.append(f"{len(found[kind])} {LABELS[kind].lower()} files ticked: tick only one.")
    files = InboxFiles(
        history=found["history"][0] if len(found["history"]) == 1 else None,
        status=found["status"][0] if len(found["status"]) == 1 else None,
        groups=found["groups"][0] if len(found["groups"]) == 1 else None,
        schedules=tuple(found["schedule"]),
    )
    if not files.paths() and not blocked:
        blocked.append("No exports ticked in the inbox." if use is not None else "No exports in the inbox.")
    return files, blocked, notes


def inbox_fingerprint(folder: Path, use: list[str] | None = None) -> str:
    """File names, sizes and times: Import refuses to apply when the files changed after the preview."""
    if not folder.is_dir():
        return ""
    parts = [
        f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}"
        for p in sorted(folder.iterdir())
        if p.is_file() and (use is None or p.name in use)
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


# ---- names ---------------------------------------------------------------------------------------------------------


class _Names:
    """Names to publisher_id. In a preview nothing is written: new people get temporary IDs."""

    def __init__(self, store: IdentityStore | None, mint: bool):
        self.store, self.mint = store, mint
        self.temp: dict[str, str] = {}
        self.new_people = 0
        self.unmatched: dict[str, list] = {}  # name -> [rows, first seen]; never leaves this module
        self.choices = store.resolutions() if store else {}  # name_norm -> choice made on the Import screen
        self.moved = store.moved_ids() if store else set()  # people marked Moved
        self.moved_back: set[str] = set()  # of those, the ones on the groups page or a schedule again

    def resolve(self, name: str) -> str | None:
        if not name:
            return None
        pid = self.store.resolve(name) if self.store else None
        return pid or self.temp.get(normalise_name(name))

    def person(self, name: str) -> str:
        """A person on the groups page or a schedule: in the congregation now (a moved person has moved back)."""
        pid = self.resolve(name)
        if pid in self.moved:
            self.moved_back.add(pid)
        if pid:
            return pid
        self.new_people += 1
        if self.mint:
            return self.store.add_person(name)
        pid = f"new-{self.new_people}"
        self.temp[normalise_name(name)] = pid
        return pid

    def miss(self, name: str, seen_on: date) -> str | None:
        """Count an unmatched name; returns the choice made for it, if any ('role:<code>')."""
        entry = self.unmatched.setdefault(name, [0, seen_on])
        entry[0] += 1
        entry[1] = min(entry[1], seen_on)
        return self.choices.get(normalise_name(name))

    def open_names(self) -> list[str]:
        """Unmatched names with no choice yet."""
        return [n for n in self.unmatched if normalise_name(n) not in self.choices]


# ---- helpers -------------------------------------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def file_date(path: Path) -> date:
    """When the export was saved (the file's modified time). The pick-up and moves keep it."""
    return datetime.fromtimestamp(path.stat().st_mtime).date()


def _load(conn, kind: str, path: Path, as_of: date, rows_in: int, rows_changed: int) -> int:
    cur = conn.execute(
        "INSERT INTO data_loads (source_type, source_file, data_as_of, loaded_at, rows_in, rows_changed) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (kind, path.name, as_of.isoformat(), _now(), rows_in, rows_changed),
    )
    return cur.lastrowid


def _not_older(conn, kind: str, as_of: date) -> None:
    latest = conn.execute("SELECT max(data_as_of) FROM data_loads WHERE source_type = ?", (kind,)).fetchone()[0]
    if latest and as_of.isoformat() < latest:
        raise ImportRefused(f"The {LABELS[kind].lower()} file is older than the one already imported ({latest}).")


def _publisher(conn, pid: str | None) -> None:
    if pid:
        conn.execute("INSERT OR IGNORE INTO publishers (publisher_id) VALUES (?)", (pid,))


# ---- sources -------------------------------------------------------------------------------------------------------


def _groups(conn, path: Path, names: _Names, as_of: date) -> SourceChange:
    _not_older(conn, "groups", as_of)
    groups = parse_group_roles(path)
    new = {names.person(n): g for g, people in sorted(groups.items()) for n, _ in people}
    roles = {names.person(n): r for people in groups.values() for n, r in people}
    current = {
        r[0]: (r[1], r[2], r[3])
        for r in conn.execute(
            "SELECT publisher_id, group_no, valid_from, group_role FROM group_membership WHERE valid_to IS NULL"
        )
    }
    # The first groups page read with roles fills them into the open rows, so leaders reach back in time.
    first_roles = conn.execute("SELECT count(*) FROM group_membership WHERE group_role IS NOT NULL").fetchone()[0] == 0
    if first_roles and current:
        for pid, (g, since, _) in current.items():
            if new.get(pid) == g and roles.get(pid):
                conn.execute(
                    "UPDATE group_membership SET group_role = ? WHERE publisher_id = ? AND valid_from = ?",
                    (roles[pid], pid, since),
                )
                current[pid] = (g, since, roles[pid])
    joined = [p for p in new if p not in current]
    moved = [p for p in new if p in current and current[p][0] != new[p]]
    role_changed = [p for p in new if p in current and current[p][0] == new[p] and current[p][2] != roles.get(p)]
    left = [p for p in current if p not in new]
    change = SourceChange(
        "groups",
        [path.name],
        as_of,
        {"joined": len(joined), "moved": len(moved), "role_changed": len(role_changed), "left": len(left)},
        {"groups": len(groups), "people": len(new), "leaders": sum(1 for p in new if roles.get(p))},
    )
    changes = len(joined) + len(moved) + len(role_changed) + len(left)
    load = _load(conn, "groups", path, as_of, len(new), changes)
    day, day_before = as_of.isoformat(), (as_of - timedelta(days=1)).isoformat()
    for pid in moved + role_changed + left:
        since = current[pid][1]
        if since == day:  # a second groups page the same day replaces the first
            conn.execute("DELETE FROM group_membership WHERE publisher_id = ? AND valid_from = ?", (pid, since))
        else:
            conn.execute(
                "UPDATE group_membership SET valid_to = ? WHERE publisher_id = ? AND valid_from = ?",
                (day_before, pid, since),
            )
    for pid in joined + moved + role_changed:
        _publisher(conn, pid)
        conn.execute(
            "INSERT INTO group_membership (publisher_id, group_no, valid_from, basis, load_id, group_role) "
            "VALUES (?, ?, ?, 'confirmed', ?, ?)",
            (pid, new[pid], day, load, roles.get(pid)),
        )
    for group_no in groups:
        key = f"SAT-{group_no}"
        conn.execute(
            "INSERT INTO group_labels (group_key, label, short_label, sort_order, valid_from) "
            "SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM group_labels WHERE group_key = ?)",
            (key, f"Group: {group_no}", f"G{group_no}", 30 + group_no, day, key),
        )
    return change


def _status(conn, path: Path, status: StatusExport, names: _Names, as_of: date) -> SourceChange:
    _not_older(conn, "status", as_of)
    maps = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT map_number, map_type, map_name FROM maps")}
    before = {
        r[0]: tuple(r[1:])
        for r in conn.execute("SELECT map_number, is_out, check_out, check_in, publisher_id FROM map_status")
    }
    rows = []
    for row in status.rows:
        pid = names.resolve(row.assigned_name) if row.is_out else None
        rows.append((row, (int(row.is_out), _iso(row.check_out), _iso(row.check_in), pid)))
    new_maps = sum(r.map_number not in maps for r, _ in rows)
    renamed = sum(r.map_number in maps and maps[r.map_number] != (r.map_type, r.map_name) for r, _ in rows)
    moved = sum(before.get(r.map_number) != state for r, state in rows) if before else len(rows)
    change = SourceChange(
        "status",
        [path.name],
        as_of,
        {"new_maps": new_maps, "renamed": renamed, "changed_state": moved},
        {"maps": len(rows), "out": sum(r.is_out for r, _ in rows)},
    )
    load = _load(conn, "status", path, as_of, len(rows), new_maps + renamed + moved)
    for row, _ in rows:
        locality, place = map_place(row.map_name)
        conn.execute(
            "INSERT INTO maps (map_number, map_type, locality_type, place, map_name, in_coverage) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (map_number) DO UPDATE SET map_type = excluded.map_type, "
            "locality_type = excluded.locality_type, place = excluded.place, map_name = excluded.map_name, "
            "in_coverage = excluded.in_coverage",
            (
                row.map_number,
                row.map_type,
                locality,
                place,
                row.map_name,
                int(row.in_coverage),
            ),
        )
    conn.execute("DELETE FROM map_status")
    for row, (is_out, check_out, check_in, pid) in rows:
        _publisher(conn, pid)
        conn.execute(
            "INSERT INTO map_status (map_number, is_out, check_out, check_in, publisher_id, load_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (row.map_number, is_out, check_out, check_in, pid, load),
        )
    return change


def _schedules(conn, paths: tuple[Path, ...], names: _Names, as_of: date | None) -> SourceChange:
    stored = {(r[0], r[1]): r[2] for r in conn.execute("SELECT on_date, service_day, publisher_id FROM schedule_days")}
    added = changed = days = 0
    dates: list[date] = []
    for path in sorted(paths, key=file_date):
        rows = parse_schedule(path)
        new = {
            (r.on.isoformat(), r.service_day): names.person(r.conductor_name) if r.conductor_name else None
            for r in rows
        }
        file_added = sum(k not in stored for k in new)
        file_changed = sum(k in stored and stored[k] != pid for k, pid in new.items())
        load = _load(conn, "schedule", path, as_of or file_date(path), len(new), file_added + file_changed)
        for (on, day), pid in new.items():
            if (on, day) not in stored or stored[(on, day)] != pid:
                _publisher(conn, pid)
                conn.execute(
                    "INSERT INTO schedule_days (on_date, service_day, publisher_id, load_id) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (on_date, service_day) DO UPDATE SET publisher_id = excluded.publisher_id, "
                    "load_id = excluded.load_id",
                    (on, day, pid, load),
                )
            stored[(on, day)] = pid
        added, changed, days = added + file_added, changed + file_changed, days + len(new)
        dates += [r.on for r in rows]
    before = conn.execute("SELECT count(*) FROM day_leaders WHERE service_day <> 'Sun'").fetchone()[0]
    _rebuild_leaders(conn)
    after = conn.execute("SELECT count(*) FROM day_leaders WHERE service_day <> 'Sun'").fetchone()[0]
    newest = max(dates) if dates else (as_of or date.today())
    return SourceChange(
        "schedule",
        [p.name for p in paths],
        as_of or newest,
        {"new_days": added, "changed_days": changed},
        {"files": len(paths), "days": days, "weekday_leader_periods": after, "periods_before": before},
    )


def _rebuild_leaders(conn) -> None:
    """Weekdays carry forward until the leader changes; each Sunday stands alone (brief section 4)."""
    conn.execute("DELETE FROM day_leaders")
    rows = conn.execute(
        "SELECT service_day, on_date, publisher_id, load_id FROM schedule_days ORDER BY service_day, on_date"
    ).fetchall()
    for day, items in groupby(rows, key=lambda r: r[0]):
        open_from, open_pid = None, None
        for _, on, pid, load in items:
            if day == "Sun":
                conn.execute(
                    "INSERT INTO day_leaders (service_day, publisher_id, valid_from, valid_to, load_id) "
                    "VALUES ('Sun', ?, ?, ?, ?)",
                    (pid, on, on, load),
                )
                continue
            if open_from is not None and pid == open_pid:
                continue
            if open_from is not None:
                last = (date.fromisoformat(on) - timedelta(days=1)).isoformat()
                conn.execute(
                    "UPDATE day_leaders SET valid_to = ? WHERE service_day = ? AND valid_from = ?",
                    (last, day, open_from),
                )
            conn.execute(
                "INSERT INTO day_leaders (service_day, publisher_id, valid_from, load_id) VALUES (?, ?, ?, ?)",
                (day, pid, on, load),
            )
            open_from, open_pid = on, pid


_KEYED = """
    SELECT map_number m, check_out co, check_in ci, coalesce(publisher_id, '') p, campaign_flag c,
           coalesce(checkout_role, '') r, status s,
           row_number() OVER (PARTITION BY map_number, check_out ORDER BY check_in, publisher_id) k
    FROM {table}
"""


def _history_map_names(conn, history, as_of: date) -> None:
    """The newest import's map names win (Michael, 9 December 2026): a history newer than the last status (same day:
    the status wins) renames maps it lists; maps the status does not list are added. Name from the latest check-out."""
    newest: dict[str, str] = {}
    for r in sorted(history, key=lambda r: r.check_out):
        newest[r.map_number] = r.map_name
    status_as_of = conn.execute("SELECT max(data_as_of) FROM data_loads WHERE source_type = 'status'").fetchone()[0]
    rename = status_as_of is None or as_of.isoformat() > status_as_of
    for number, name in sorted(newest.items()):
        locality, place = map_place(name)
        conn.execute(
            "INSERT INTO maps (map_number, map_name, locality_type, place, in_coverage) VALUES (?, ?, ?, ?, 1) "
            + (
                "ON CONFLICT (map_number) DO UPDATE SET map_name = excluded.map_name, "
                "locality_type = excluded.locality_type, place = excluded.place"
                if rename
                else "ON CONFLICT (map_number) DO NOTHING"
            ),
            (number, name, locality, place),
        )


def _history(
    conn, path: Path, status: StatusExport | None, names: _Names, as_of: date, first_import: bool
) -> tuple[SourceChange, int]:
    _not_older(conn, "history", as_of)
    history = parse_history(path)
    conn.execute(
        "CREATE TEMP TABLE new_assignments AS SELECT map_number, publisher_id, check_out, check_in, days_out, "
        "status, campaign_flag, data_flag, handover, checkout_role FROM assignments WHERE 0"
    )
    handovers = find_handovers(history)
    problems = find_problems(history, status)
    red = {p.row_no: p.kind for p in problems if p.severity == RED}
    # Decisions made on the Import screen's Review, remembered by problem key (decisions log, Import review redesign)
    remembered = {r[0]: r[1] for r in conn.execute("SELECT problem_key, decision FROM row_decisions")}
    decided = {p.row_no: remembered.get(problem_key(p), "accept") for p in problems if p.severity != RED}
    copies = {p.row_no for p in problems if p.kind == "duplicate" and decided[p.row_no] != "keep_both"}
    as_entered = {n for n, d in decided.items() if d == "keep_as_entered"}  # not a handover: the dates as entered
    excluded = {n for n, d in decided.items() if d == "exclude"}
    excluded_twice = {  # an excluded duplicate: the first entry goes too, not just the copy
        (r.map_number, normalise_name(r.publisher_name), r.check_out)
        for r in history
        if r.row_no in excluded and r.row_no in copies
    }
    for row in history:
        if row.row_no in copies:
            continue
        if (row.map_number, normalise_name(row.publisher_name), row.check_out) in excluded_twice:
            excluded.add(row.row_no)
        # an assumed handover ends on the next check-out
        check_in = row.check_in if row.row_no in as_entered else handovers.get(row.row_no, row.check_in)
        pid = names.resolve(row.publisher_name)
        flag = role = None
        if pid is None and row.publisher_name:
            choice = names.miss(row.publisher_name, row.check_out or as_of) or ""
            if choice.startswith("role:"):
                role = choice.removeprefix("role:")  # a role title, not a person (decisions log, role titles)
            else:
                flag = "unmatched_name"
        if row.date_problem or row.check_out is None:
            state, days_out, flag = "needs_review", None, "bad_date"
        elif check_in is not None and check_in < row.check_out:
            state, days_out, flag = "needs_review", None, "check_in_before_check_out"
        elif row.row_no in red:  # not used until fixed in Deckhand
            state, days_out, flag = "needs_review", None, red[row.row_no]
        elif row.row_no in excluded:  # excluded on the Import screen
            state, days_out, flag = "needs_review", None, "excluded"
        elif check_in is None:
            state, days_out = "out", None
        else:
            state, days_out = "returned", (check_in - row.check_out).days
            if row.row_no in handovers and check_in != row.check_in:
                flag = "handover_assumed"
        conn.execute(
            "INSERT INTO temp.new_assignments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row.map_number,
                pid,
                (row.check_out or as_of).isoformat(),
                _iso(check_in),
                days_out,
                state,
                int(row.campaign),
                flag,
                int(row.row_no in handovers and row.row_no not in as_entered),
                role,
            ),
        )
    diff = conn.execute(
        f"""
        WITH o AS ({_KEYED.format(table="main.assignments")}), n AS ({_KEYED.format(table="temp.new_assignments")})
        SELECT
            (SELECT count(*) FROM n LEFT JOIN o ON o.m = n.m AND o.co = n.co AND o.k = n.k WHERE o.m IS NULL),
            (SELECT count(*) FROM o LEFT JOIN n ON o.m = n.m AND o.co = n.co AND o.k = n.k WHERE n.m IS NULL),
            (SELECT count(*) FROM o JOIN n ON o.m = n.m AND o.co = n.co AND o.k = n.k
                WHERE o.ci IS NULL AND n.ci IS NOT NULL),
            (SELECT count(*) FROM o JOIN n ON o.m = n.m AND o.co = n.co AND o.k = n.k
                WHERE NOT (o.ci IS NULL AND n.ci IS NOT NULL)
                AND NOT (o.ci IS n.ci AND o.p = n.p AND o.c = n.c AND o.r = n.r AND o.s = n.s)),
            (SELECT count(*) FROM o)
        """
    ).fetchone()
    added, removed, returned, changed, stored = diff
    if not first_import and removed > max(REMOVED_LIMIT[0], REMOVED_LIMIT[1] * stored):
        raise ImportRefused(
            f"The map history is missing {removed} of the {stored} rows already stored. "
            "Was it exported with a date filter? Export the full history and try again."
        )
    load = _load(conn, "history", path, as_of, len(history), added + removed + returned + changed)
    conn.executemany(
        "INSERT INTO history_problems (load_id, kind, row_no, map_number, check_out, check_in, severity) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(load, p.kind, p.row_no, p.map_number, _iso(p.check_out), _iso(p.check_in), p.severity) for p in problems],
    )
    _history_map_names(conn, history, as_of)
    if added or removed or returned or changed:
        conn.execute("DELETE FROM assignments")
        conn.execute(
            "INSERT INTO publishers (publisher_id) SELECT DISTINCT publisher_id FROM temp.new_assignments "
            "WHERE publisher_id IS NOT NULL AND publisher_id NOT IN (SELECT publisher_id FROM publishers)"
        )
        conn.execute(
            "INSERT INTO assignments (map_number, publisher_id, check_out, check_in, days_out, status, "
            "campaign_flag, data_flag, handover, checkout_role, load_id) SELECT map_number, publisher_id, "
            "check_out, check_in, days_out, status, campaign_flag, data_flag, handover, checkout_role, ? "
            "FROM temp.new_assignments",
            (load,),
        )
    review = conn.execute("SELECT count(*) FROM temp.new_assignments WHERE status = 'needs_review'").fetchone()[0]
    conn.execute("DROP TABLE temp.new_assignments")
    change = SourceChange(
        "history",
        [path.name],
        as_of,
        {"added": added, "returned": returned, "changed": changed, "removed": removed},
        {"rows": len(history), "needs_review": review, "handovers": len(handovers)},
    )
    return change, problems


HANDOVER_NOTE = "Handed to another leader mid-way; the map kept being worked (handover, not a return)."


def _handover_notes(conn) -> None:
    """One map note per handover (decisions log): information, not a metric or a flag needing a reason.
    Notes for handovers still in the history are kept as they are; ones no longer there are removed."""
    handovers = "SELECT map_number, check_in FROM assignments WHERE handover = 1"
    conn.execute(
        f"DELETE FROM annotations WHERE trigger = 'handover' AND source = 'rule' "
        f"AND (scope_key, date_from) NOT IN ({handovers})"
    )
    conn.execute(
        "INSERT INTO annotations (scope_type, scope_key, date_from, date_to, trigger, reason_text, source, status, "
        f"created_on) SELECT DISTINCT 'map', h.map_number, h.check_in, h.check_in, 'handover', ?, 'rule', "
        f"'confirmed', ? FROM ({handovers}) h WHERE NOT EXISTS (SELECT 1 FROM annotations a WHERE "
        "a.trigger = 'handover' AND a.scope_key = h.map_number AND a.date_from = h.check_in)",
        (HANDOVER_NOTE, _now()),
    )


def _derive(conn, reliable_from: date) -> None:
    """Group fields from the membership rows (brief section 5); publisher first and last seen."""
    rf = reliable_from.isoformat()
    covering = (
        "FROM group_membership m WHERE m.publisher_id = assignments.publisher_id AND m.valid_from <= "
        "assignments.check_out AND (m.valid_to IS NULL OR m.valid_to >= assignments.check_out)"
    )
    earliest = "FROM group_membership m WHERE m.publisher_id = assignments.publisher_id"
    conn.execute("UPDATE assignments SET group_no = NULL, group_basis = 'unknown', assignment_kind = 'unknown'")
    conn.execute(
        f"UPDATE assignments SET group_no = (SELECT m.group_no {covering}), group_basis = 'confirmed', "
        f"assignment_kind = 'group' WHERE check_out >= ? AND EXISTS (SELECT 1 {covering})",
        (rf,),
    )
    # Before the first groups snapshot but inside the reliable window: the earliest known group, assumed.
    conn.execute(
        f"UPDATE assignments SET group_no = (SELECT m.group_no {earliest} ORDER BY m.valid_from LIMIT 1), "
        f"group_basis = 'assumed', assignment_kind = 'group' "
        f"WHERE check_out >= ? AND group_no IS NULL AND check_out < (SELECT min(m.valid_from) {earliest})",
        (rf,),
    )
    _derive_group_credit(conn, reliable_from)
    conn.execute(
        """
        UPDATE publishers SET
            first_seen = (SELECT min(check_out) FROM assignments a WHERE a.publisher_id = publishers.publisher_id),
            last_seen  = (SELECT max(check_out) FROM assignments a WHERE a.publisher_id = publishers.publisher_id)
        """
    )


_LEADER_PERIODS = """
    SELECT d.publisher_id p, upper(d.service_day) k, d.valid_from f, coalesce(d.valid_to, '9999-12-31') t
      FROM day_leaders d WHERE d.publisher_id IS NOT NULL
    UNION ALL
    SELECT m.publisher_id, 'SAT-' || m.group_no,
           CASE WHEN m.valid_from = (SELECT min(e.valid_from) FROM group_membership e WHERE e.publisher_id =
                m.publisher_id) AND :rf < m.valid_from THEN :rf ELSE m.valid_from END,
           coalesce(m.valid_to, '9999-12-31')
      FROM group_membership m WHERE m.group_role IS NOT NULL
"""
_SERVICE_DAY = {"MON": "Mon", "TUE": "Tue", "WED": "Wed", "THU": "Thu", "FRI": "Fri", "SUN": "Sun"}


def _derive_group_credit(conn, reliable_from: date) -> None:
    """Decisions log 2026-12-09: a check-out counts for the groups its person was a leader of while the map was held
    (check-out to check-in; still out or check-in before check-out: the check-out date). Saturday leaders reach back
    to group_reliable_from before their first groups page, like group_no. service_day is the one group's day, or NULL
    when shared or none."""
    rf = reliable_from.isoformat()
    rows = conn.execute(
        f"""
        SELECT a.assignment_id, l.k
          FROM assignments a
          JOIN ({_LEADER_PERIODS}) l ON l.p = a.publisher_id AND l.f <= max(a.check_out, coalesce(a.check_in, ''))
                                     AND l.t >= a.check_out
          LEFT JOIN group_labels g ON g.group_key = l.k
         WHERE a.check_out >= :rf
         GROUP BY a.assignment_id, l.k
         ORDER BY a.assignment_id, coalesce(min(g.sort_order), 999), l.k
        """,
        {"rf": rf},
    ).fetchall()
    led: dict[int, list[str]] = {}
    for aid, key in rows:
        led.setdefault(aid, []).append(key)
    conn.execute(
        "UPDATE assignments SET led_groups = NULL, service_day = NULL, group_credit = CASE "
        "WHEN check_out < ? OR publisher_id IS NULL THEN 'unknown' ELSE 'non_leader' END",
        (rf,),
    )
    conn.executemany(
        "UPDATE assignments SET led_groups = ?, group_credit = ?, service_day = ? WHERE assignment_id = ?",
        [
            (
                ",".join(keys),
                "one" if len(keys) == 1 else "shared",
                (_SERVICE_DAY.get(keys[0]) or "Sat") if len(keys) == 1 else None,
                aid,
            )
            for aid, keys in led.items()
        ],
    )


# ---- the run -------------------------------------------------------------------------------------------------------


def _run(conn, files: InboxFiles, names: _Names, reliable_from: date, as_of: date | None) -> ImportPreview:
    preview = ImportPreview()
    first_history = conn.execute("SELECT count(*) FROM assignments").fetchone()[0] == 0
    status = parse_status(files.status) if files.status else None
    if files.groups:
        preview.sources.append(_groups(conn, files.groups, names, as_of or file_date(files.groups)))
    if files.schedules:  # before status: a map can be out to someone first named in a schedule
        preview.sources.append(_schedules(conn, files.schedules, names, as_of))
    if files.status:
        status_as_of = as_of or status.generated_on or file_date(files.status)
        preview.sources.append(_status(conn, files.status, status, names, status_as_of))
    if files.history:
        change, problems = _history(
            conn, files.history, status, names, as_of or file_date(files.history), first_history
        )
        preview.sources.append(change)
        preview.history_problems = sum(p.severity == RED for p in problems)
        preview.history_assumed = len(problems) - preview.history_problems
        open_names = names.open_names()
        preview.unmatched_names = len(open_names)
        preview.unmatched_rows = sum(names.unmatched[n][0] for n in open_names)
    _derive(conn, reliable_from)
    _handover_notes(conn)
    preview.pending = conn.execute("SELECT count(*) FROM pending_from_status").fetchone()[0]
    preview.new_people = names.new_people
    preview.moved_back = len(names.moved_back)
    return preview


def _transaction(coverage_path: Path, identity_dir: Path, work, commit: bool) -> ImportPreview:
    conn = open_coverage(coverage_path, identity_dir)
    conn.isolation_level = None  # explicit BEGIN / COMMIT / ROLLBACK
    try:
        conn.execute("BEGIN")
        try:
            preview = work(conn)
        except (ImportRefused, FormatError) as exc:
            conn.execute("ROLLBACK")
            return ImportPreview(blocked=[str(exc)])
        except sqlite3.Error:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT" if commit else "ROLLBACK")
        return preview
    finally:
        conn.close()


def preview_import(
    files: InboxFiles,
    identity_dir: Path,
    coverage_path: Path,
    *,
    reliable_from: date,
    as_of: date | None = None,
    app_mode: str = "normal",
) -> ImportPreview:
    """What the import would change. Writes nothing to coverage.db.

    The one write: unmatched history names are recorded in identity.db (when it exists), so they can be matched on
    the Import screen before the import; the choices then apply to this import (decisions log, Import page flow).
    """
    store = open_identity_readonly(identity_dir, app_mode=app_mode)
    try:
        names = _Names(store, mint=False)
        result = _transaction(
            coverage_path, identity_dir, lambda c: _run(c, files, names, reliable_from, as_of), commit=False
        )
    finally:
        if store:
            store.close()
    if store and names.unmatched and not result.blocked:
        with open_identity(identity_dir, app_mode=app_mode) as writable:
            for name, (rows, seen) in names.unmatched.items():
                writable.set_unmatched(name, seen, rows)
    return result


def apply_import(
    files: InboxFiles,
    identity_dir: Path,
    coverage_path: Path,
    *,
    reliable_from: date,
    as_of: date | None = None,
    app_mode: str = "normal",
    log_path: Path | None = None,
    delete_files: bool = True,
) -> ImportPreview:
    """Import and commit; then record unmatched names and delete the imported files."""
    log = get_logger()
    with open_identity(identity_dir, app_mode=app_mode) as store:
        handler = add_file_log(log_path, store.labelled_names) if log_path else None
        try:
            names = _Names(store, mint=True)
            result = _transaction(
                coverage_path, identity_dir, lambda c: _run(c, files, names, reliable_from, as_of), commit=True
            )
            if result.blocked:
                log.warning("import refused: %s", "; ".join(result.blocked))
                return result
            for name, (rows, seen) in names.unmatched.items():
                store.set_unmatched(name, seen, rows)
            for pid in names.moved_back:
                store.move_back(pid)
            result.applied = True
            for source in result.sources:
                log.info("%s: %s %s", source.kind, source.counts, source.facts)
            if result.history_problems:
                log.warning("history: %d problems to fix in Deckhand (import continued)", result.history_problems)
        finally:
            if handler:
                log.removeHandler(handler)
                handler.close()
    if delete_files:
        for path in files.paths():
            try:
                path.unlink()
                result.deleted.append(path.name)
            except OSError:
                result.notes.append(f"{path.name} could not be deleted; delete it by hand.")
    return result


# ---- Phase 0 form, kept for the canary test and make-demo ------------------------------------------------------------


@dataclass
class ImportSummary:
    """Name-free counts, safe to print or show."""

    maps: int = 0
    assignments: int = 0
    publishers: int = 0
    group_members: int = 0
    unmatched_names: int = 0
    unmatched_rows: int = 0
    needs_review: int = 0
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ExportFiles:
    history: Path
    status: Path
    schedule: Path
    groups: Path


def import_exports(
    files: ExportFiles,
    identity_dir: Path,
    coverage_path: Path,
    *,
    as_of: date,
    reliable_from: date,
    log_path: Path | None = None,
) -> ImportSummary:
    """Import one of each export, keeping the files. Refuses if anything blocks."""
    inbox = InboxFiles(files.history, files.status, files.groups, (files.schedule,))
    result = apply_import(
        inbox,
        identity_dir,
        coverage_path,
        reliable_from=reliable_from,
        as_of=as_of,
        log_path=log_path,
        delete_files=False,
    )
    if result.blocked:
        raise ImportRefused("; ".join(result.blocked))
    history, status, groups = result.source("history"), result.source("status"), result.source("groups")
    conn = open_coverage(coverage_path, identity_dir)
    try:
        publishers = conn.execute("SELECT count(*) FROM publishers").fetchone()[0]
    finally:
        conn.close()
    return ImportSummary(
        maps=status.facts["maps"],
        assignments=history.facts["rows"],
        publishers=publishers,
        group_members=groups.facts["people"],
        unmatched_names=result.unmatched_names,
        unmatched_rows=result.unmatched_rows,
        needs_review=history.facts["needs_review"],
    )
