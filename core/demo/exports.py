"""Write a synthetic world as look-alike raw exports (brief section 4), for tests and parser development.

These files contain the invented names, like a real inbox would. Write them only to a temporary folder or a test
fixture folder. Layouts follow the brief; details the brief does not give (title text, the groups page markup,
the schedule sheet name) are guesses, labelled assumed, to be checked against real inspect output in Phase 1.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import Workbook

from core.demo.world import Checkout, World

HISTORY_FILE = "Map-History.xlsx"
STATUS_FILE = "Maps_Export.xlsx"
SCHEDULE_FILE = "Weekly_Schedule.xlsx"
GROUPS_FILE = "Groups.html"
_DAY_NAMES = {
    "Mon": "Monday",
    "Tue": "Tuesday",
    "Wed": "Wednesday",
    "Thu": "Thursday",
    "Fri": "Friday",
    "Sun": "Sunday",
}
# Role tags by position in the world (stable when people move): leaders (Overseer, Servant, Assistant) and two the
# parser drops. Decisions log 2026-12-09.
_ROLE_TAGS = {0: "[Overseer]", 5: "[Servant]", 1: "[Assistant]", 6: "[Assistant]", 3: "[Elder]", 8: "[Pioneer]"}


def dmy(day: date | None) -> str:
    """Dates are d/m/yyyy text in the real exports."""
    return f"{day.day}/{day.month}/{day.year}" if day else ""


def _written_name(world: World, row: Checkout) -> str:
    return row.written_name or world.person(row.person_key).name


def write_history(world: World, folder: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Map-History"
    ws.append(["Map History"])  # title row; header is on row 2
    ws.append(["Number", "Name", "Publisher", "Check-out", "Check-in", "Campaign"])
    for row in world.history:
        name = row.written_map_name or world.map(row.map_number).name
        ws.append(
            [
                row.map_number,
                name,
                _written_name(world, row),
                dmy(row.check_out),
                dmy(row.check_in),
                "Yes" if row.campaign else "",
            ]
        )
    grid = wb.create_sheet("S-13")  # print grid: the parser ignores it
    grid.append(["S-13", "print grid", world.person(0).name])
    path = folder / HISTORY_FILE
    wb.save(path)
    return path


def write_status(world: World, folder: Path) -> Path:
    latest: dict[str, Checkout] = {}
    for row in world.history:
        if row.map_number not in latest or row.check_out >= latest[row.map_number].check_out:
            latest[row.map_number] = row
    wb = Workbook()
    ws = wb.active
    ws.title = "Maps"
    ws.append(["Maps Export"])
    ws.append(["Map No.", "Map Type", "Map Name", "Count", "In", "Out", "Assigned", "CheckOut", "CheckIn"])
    for i, m in enumerate(world.maps):
        last = latest.get(m.number)
        if m.number == world.pending.map_number:  # assigned after the history download
            out, who = world.pending, world.person(world.pending.person_key).name
            check_out, check_in = world.pending.check_out, last.check_in if last else None
        elif last and last.check_in is None:  # out now: CheckIn shows the previous return
            previous = [r for r in world.history if r.map_number == m.number and r.check_in and r is not last]
            out, who = last, _written_name(world, last)
            check_out, check_in = last.check_out, max((r.check_in for r in previous), default=None)
        else:
            out, who = None, ""
            check_out, check_in = (last.check_out, last.check_in) if last else (None, None)
        ws.append(
            [
                m.number,
                m.map_type,
                m.name,
                (i * 7) % 5,
                "" if out else "X",
                "X" if out else "",
                who,
                dmy(check_out),
                dmy(check_in),
            ]
        )
    ws.append(["", f"Report Generated: {dmy(world.as_of)} 2:33:14 am"])  # as in the real export
    path = folder / STATUS_FILE
    wb.save(path)
    return path


_MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def _long(d: date) -> str:
    return f"{d.day} {_MONTH_NAMES[d.month - 1]} {d.year}"  # '2 November 2026', as in the real export


def write_schedule(world: World, folder: Path) -> Path:
    monday = world.as_of.toordinal() - world.as_of.weekday()
    offsets = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sun": 6}  # no Saturday row
    wb = Workbook()
    ws = wb.active
    ws.title = "Field Service Schedule"
    ws.append(["Day", "Date", "Time", "Description", "Conductor"])
    for day, offset in offsets.items():
        leader = world.leaders.get(day)
        ws.append(
            [
                _DAY_NAMES[day],
                _long(date.fromordinal(monday + offset)),
                "9:00",
                "Field Service",
                world.person(leader).name if leader is not None else "",
            ]
        )
    path = folder / SCHEDULE_FILE
    wb.save(path)
    return path


def write_groups(world: World, folder: Path) -> Path:
    parts = ["<!DOCTYPE html>", "<html><head><title>Groups</title></head><body>", "<h1>Groups</h1>"]
    for group_no in world.group_numbers:
        # Like the real page (8 December 2026): the label is a bold span, not a heading.
        parts.append('<div class="container h-100 bg-secondary-shade"><div class="row">')
        parts.append(
            f'<div class="col text-primary pt-2 mb-0 large-x"><span class="d-block text-truncate fw-bold">'
            f"Group {group_no}</span></div></div>"
        )
        for i, p in enumerate(world.people):
            if p.group_no != group_no:
                continue
            tag = f" {_ROLE_TAGS[i % 10]}" if i % 10 in _ROLE_TAGS else ""
            parts.append(f'<div class="row"><div class="col"><span>{p.name}{tag}</span></div></div>')
        parts.append("</div>")
    parts.append("</body></html>")
    path = folder / GROUPS_FILE
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def write_all(world: World, folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return {
        "history": write_history(world, folder),
        "status": write_status(world, folder),
        "schedule": write_schedule(world, folder),
        "groups": write_groups(world, folder),
    }
