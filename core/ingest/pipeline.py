"""Import pipeline: parsed rows (with names) -> core.identity swaps names for publisher_id -> coverage.db.

This is the only import code allowed to use core.identity (allow-list in pyproject.toml). Nothing written to
coverage.db, the log or the returned summary holds a name.

Phase 0 form: imports the four exports into an EMPTY coverage.db. Phase 1 adds diff-based re-import, data checks,
pending detection, data-as-of handling and the Import screen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from core.db import open_coverage
from core.identity import IdentityStore, open_identity
from core.ingest.groups_html import parse_groups
from core.ingest.history import parse_history
from core.ingest.history_checks import find_problems
from core.ingest.schedule import parse_schedule
from core.ingest.status import parse_status
from core.logs import add_file_log, get_logger

_MAP_NAME = re.compile(r"^(City|SemiRural|Township|Rural)\s*-\s*(.+?)\s+\d+\s*$")  # assumed wording


class ImportRefused(RuntimeError):
    pass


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


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def _load(conn, source_type: str, path: Path, as_of: date, rows_in: int) -> int:
    cur = conn.execute(
        "INSERT INTO data_loads (source_type, source_file, data_as_of, loaded_at, rows_in, rows_changed) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (source_type, path.name, as_of.isoformat(), _now(), rows_in, rows_in),
    )
    return cur.lastrowid


def _person(store: IdentityStore, name: str) -> str:
    return store.resolve(name) or store.add_person(name)


def import_exports(
    files: ExportFiles,
    identity_dir: Path,
    coverage_path: Path,
    *,
    as_of: date,
    reliable_from: date,
    log_path: Path | None = None,
) -> ImportSummary:
    log = get_logger()
    with open_identity(identity_dir) as store:
        handler = add_file_log(log_path, store.labelled_names) if log_path else None
        try:
            return _run(files, store, coverage_path, identity_dir, as_of, reliable_from, log)
        finally:
            if handler:
                log.removeHandler(handler)
                handler.close()


def _run(files, store, coverage_path, identity_dir, as_of, reliable_from, log) -> ImportSummary:
    summary = ImportSummary()
    conn = open_coverage(coverage_path, identity_dir)
    try:
        if conn.execute("SELECT count(*) FROM data_loads").fetchone()[0]:
            raise ImportRefused("coverage.db already has data; re-import arrives in Phase 1.")
        with conn:
            # Groups first: the group list is the register of current people.
            groups = parse_groups(files.groups)
            load = _load(conn, "groups", files.groups, as_of, sum(len(m) for m in groups.values()))
            members: dict[str, int] = {}
            for group_no, names in sorted(groups.items()):
                for name in names:
                    members[_person(store, name)] = group_no
                conn.execute(
                    "INSERT OR IGNORE INTO group_labels (group_key, label, short_label, sort_order, valid_from) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        f"SAT-{group_no}",
                        f"Saturday Group {group_no}",
                        f"Sat G{group_no}",
                        30 + group_no,
                        as_of.isoformat(),
                    ),
                )
            for pid, group_no in members.items():
                conn.execute("INSERT OR IGNORE INTO publishers (publisher_id) VALUES (?)", (pid,))
                conn.execute(
                    "INSERT INTO group_membership (publisher_id, group_no, valid_from, basis, load_id) "
                    "VALUES (?, ?, ?, 'confirmed', ?)",
                    (pid, group_no, as_of.isoformat(), load),
                )
            summary.group_members = len(members)
            log.info("groups: %d groups, %d members", len(groups), len(members))

            # Maps from the status export (clean names, the 01 and R00 exclusions).
            status = parse_status(files.status)
            _load(conn, "status", files.status, status.generated_on or as_of, len(status.rows))
            for row in status.rows:
                match = _MAP_NAME.match(row.map_name)
                conn.execute(
                    "INSERT INTO maps (map_number, map_type, locality_type, place, map_name, in_coverage) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        row.map_number,
                        row.map_type,
                        match.group(1) if match else None,
                        match.group(2) if match else None,
                        row.map_name,
                        int(row.in_coverage),
                    ),
                )
            summary.maps = len(status.rows)

            # Weekday leaders carry forward; Sunday rotates, one row per Sunday (decisions log).
            schedule = parse_schedule(files.schedule)
            load = _load(conn, "schedule", files.schedule, as_of, len(schedule))
            for row in schedule:
                pid = _person(store, row.conductor_name) if row.conductor_name else None
                if pid:
                    conn.execute("INSERT OR IGNORE INTO publishers (publisher_id) VALUES (?)", (pid,))
                conn.execute(
                    "INSERT INTO day_leaders (service_day, publisher_id, valid_from, valid_to, load_id) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        row.service_day,
                        pid,
                        row.on.isoformat(),
                        row.on.isoformat() if row.service_day == "Sun" else None,
                        load,
                    ),
                )

            # History: unmatched names are recorded in identity.db and their rows kept without a publisher_id.
            history = parse_history(files.history)
            load = _load(conn, "history", files.history, as_of, len(history))
            problems = find_problems(history, status)
            conn.executemany(
                "INSERT INTO history_problems (load_id, kind, row_no, map_number, check_out, check_in) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [(load, p.kind, p.row_no, p.map_number, _iso(p.check_out), _iso(p.check_in)) for p in problems],
            )
            if problems:
                log.warning("history: %d problems to fix in Deckhand (import continued)", len(problems))
            known_maps = {r[0] for r in conn.execute("SELECT map_number FROM maps")}
            unmatched_seen: set[str] = set()
            for row in history:
                if row.map_number not in known_maps:
                    conn.execute(
                        "INSERT INTO maps (map_number, map_name, in_coverage) VALUES (?, ?, 1)",
                        (row.map_number, row.map_name),
                    )
                    known_maps.add(row.map_number)
                pid = store.resolve(row.publisher_name) if row.publisher_name else None
                flag = None
                if pid is None and row.publisher_name:
                    store.record_unmatched(row.publisher_name, row.check_out or as_of)
                    unmatched_seen.add(row.publisher_name.casefold())
                    summary.unmatched_rows += 1
                    flag = "unmatched_name"
                if pid:
                    conn.execute("INSERT OR IGNORE INTO publishers (publisher_id) VALUES (?)", (pid,))
                if row.date_problem or row.check_out is None:
                    status_value, days_out, flag = "needs_review", None, "bad_date"
                elif row.check_in is None:
                    status_value, days_out = "out", None
                elif row.check_in < row.check_out:
                    status_value, days_out, flag = "needs_review", None, "check_in_before_check_out"
                else:
                    status_value, days_out = "returned", (row.check_in - row.check_out).days
                group_no = members.get(pid) if pid and row.check_out and row.check_out >= reliable_from else None
                conn.execute(
                    "INSERT INTO assignments (map_number, publisher_id, check_out, check_in, days_out, status, "
                    "campaign_flag, assignment_kind, group_no, group_basis, data_flag, load_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        row.map_number,
                        pid,
                        (row.check_out or as_of).isoformat(),
                        row.check_in.isoformat() if row.check_in else None,
                        days_out,
                        status_value,
                        int(row.campaign),
                        "group" if group_no else "unknown",
                        group_no,
                        "assumed" if group_no else "unknown",
                        flag,
                        load,
                    ),
                )
                summary.needs_review += status_value == "needs_review"
            summary.assignments = len(history)
            summary.unmatched_names = len(unmatched_seen)
            conn.execute(
                """
                UPDATE publishers SET
                    first_seen = (SELECT min(check_out) FROM assignments a
                                  WHERE a.publisher_id = publishers.publisher_id),
                    last_seen  = (SELECT max(check_out) FROM assignments a
                                  WHERE a.publisher_id = publishers.publisher_id)
                """
            )
            summary.publishers = conn.execute("SELECT count(*) FROM publishers").fetchone()[0]
            log.info(
                "history: %d rows, %d unmatched names on %d rows, %d need review",
                summary.assignments,
                summary.unmatched_names,
                summary.unmatched_rows,
                summary.needs_review,
            )
    finally:
        conn.close()
    return summary
