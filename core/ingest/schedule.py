"""Weekly schedule export: Day, Date, Time, Description, Conductor; Mon to Fri and Sun (brief section 4).

Confirmed on the real export (8 December 2026): one sheet "Field Service Schedule", headings on row 1, dates as
text like "2 November 2026", Conductor sometimes blank.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from core.ingest.common import FormatError, header_index, parse_long_date, read_sheet, text

HEADINGS = ("Day", "Date", "Time", "Description", "Conductor")
DAYS = {"monday": "Mon", "tuesday": "Tue", "wednesday": "Wed", "thursday": "Thu", "friday": "Fri", "sunday": "Sun"}


@dataclass(frozen=True)
class ScheduleRow:
    service_day: str
    on: date
    conductor_name: str  # a NAME (or blank): only core.ingest.pipeline may look at it


def parse_schedule(path: Path) -> list[ScheduleRow]:
    rows = read_sheet(path, None)
    header_row, col = header_index(rows, HEADINGS, "schedule")
    out = []
    for row_no, row in enumerate(rows[header_row + 1 :], start=header_row + 2):
        day = text(row[col["Day"]]).lower()
        if not day:
            continue
        if day not in DAYS:
            raise FormatError(f"schedule row {row_no}: Day is not Monday to Friday or Sunday")
        on = parse_long_date(row[col["Date"]])
        if on is None:
            raise FormatError(f"schedule row {row_no}: Date is blank")
        out.append(ScheduleRow(DAYS[day], on, text(row[col["Conductor"]])))
    return out
