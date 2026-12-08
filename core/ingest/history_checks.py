"""History problems that can be fixed in Deckhand and re-exported (decisions log, 8 December 2026).

Flagged before any report: Check files lists them, the import still runs (Michael chose warn, not block), and the
numbers carry a warning until a clean re-export arrives. Problems are name-free: map number, map name, dates and the
spreadsheet row are enough to find the entry in Deckhand.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from core.ingest.common import FormatError
from core.ingest.history import HistoryRow
from core.ingest.status import StatusExport

KINDS = {
    "unreadable": "A date can't be read. Re-enter the dates of this check-out in Deckhand.",
    "backwards": "Check-in is before check-out. Correct one of the two dates in Deckhand.",
    "duplicate": "The same check-out is entered twice (same map, person and date). Delete one in Deckhand.",
    "overlap": "Checked out again (same kind: regular or campaign) before this was returned. Correct the check-in.",
    "future": "A date is after the export date. Correct it in Deckhand.",
    "open_but_in": "Not returned in the history, but the map status says the map is in. Add the check-in in Deckhand.",
}


@dataclass(frozen=True)
class Problem:
    kind: str
    row_no: int
    map_number: str
    map_name: str
    check_out: date | None
    check_in: date | None
    next_row: int | None = None  # overlap: the check-out that started before this one was returned
    next_campaign: bool = False

    @property
    def fix(self) -> str:
        if self.kind == "overlap" and self.next_row:
            return f"{KINDS[self.kind]} Next check-out: row {self.next_row}."
        return KINDS[self.kind]


def find_problems(
    rows: list[HistoryRow], status: StatusExport | None = None, today: date | None = None
) -> list[Problem]:
    out: list[Problem] = []

    def flag(kind: str, r: HistoryRow) -> None:
        out.append(Problem(kind, r.row_no, r.map_number, r.map_name, r.check_out, r.check_in))

    seen: set[tuple] = set()
    by_map: dict[tuple[str, bool], list[HistoryRow]] = defaultdict(list)  # regular and campaign streams apart
    limit = (status.generated_on if status and status.generated_on else None) or today
    for r in rows:
        if r.date_problem:
            flag("unreadable", r)
            continue
        key = (r.map_number, r.publisher_name, r.check_out)
        if key in seen:
            flag("duplicate", r)
            continue
        seen.add(key)
        if r.check_out and r.check_in and r.check_in < r.check_out:
            flag("backwards", r)
        elif limit and any(d and d > limit for d in (r.check_out, r.check_in)):
            flag("future", r)
        if r.check_out:
            by_map[(r.map_number, r.campaign)].append(r)

    in_now = {s.map_number for s in status.rows if not s.is_out} if status else set()
    # A campaign check-out while a regular one is open is normal lending (Michael, 8 December 2026): only clashes
    # within the same stream are overlaps.
    for (number, _campaign), entries in by_map.items():
        entries.sort(key=lambda r: r.check_out)
        for earlier, later in zip(entries, entries[1:], strict=False):
            if earlier.check_in is None or earlier.check_in > later.check_out:
                if not (earlier.check_in and earlier.check_in < earlier.check_out):  # already flagged backwards
                    out.append(
                        Problem(
                            "overlap",
                            earlier.row_no,
                            earlier.map_number,
                            earlier.map_name,
                            earlier.check_out,
                            earlier.check_in,
                            later.row_no,
                            later.campaign,
                        )
                    )
        last = entries[-1]
        if last.check_in is None and number in in_now:
            flag("open_but_in", last)
    out.sort(key=lambda p: (p.map_number, p.check_out or date.min, p.row_no))
    return out


def newest_exports(folder: Path) -> dict[str, Path]:
    """The newest map history and map status export in a folder, by kind."""
    from core.ingest.detect import detect_kind

    files: dict[str, Path] = {}
    if not folder.is_dir():
        return files
    for path in sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime):
        if path.is_file() and path.suffix.lower() in (".xlsx", ".xlsm"):
            try:
                kind = detect_kind(path)
            except Exception:  # an unreadable file is reported by inspect, not here
                continue
            if kind in ("history", "status"):
                files[kind] = path
    return files


def folder_problems(folder: Path) -> list[Problem] | None:
    """Problems in the newest map history in a folder (with the newest status export, if any). None: no history."""
    from core.ingest.history import parse_history
    from core.ingest.status import parse_status

    files = newest_exports(folder)
    if "history" not in files:
        return None
    try:
        rows = parse_history(files["history"])
        status = parse_status(files["status"]) if "status" in files else None
    except FormatError:
        return None
    return find_problems(rows, status)
