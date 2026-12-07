"""Map history export: sheet Map-History, header on row 2 (brief section 4). The S-13 sheet is ignored."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from core.ingest.common import FormatError, header_index, parse_dmy, read_sheet, text

HEADINGS = ("Number", "Name", "Publisher", "Check-out", "Check-in", "Campaign")


@dataclass(frozen=True)
class HistoryRow:
    row_no: int  # spreadsheet row number, for messages
    map_number: str
    map_name: str
    publisher_name: str  # a NAME: only core.ingest.pipeline may look at it
    check_out: date | None
    check_in: date | None
    campaign: bool
    date_problem: bool = False


def parse_history(path: Path) -> list[HistoryRow]:
    rows = read_sheet(path, "Map-History")
    header_row, col = header_index(rows, HEADINGS, "Map-History")
    out = []
    for offset, row in enumerate(rows[header_row + 1 :], start=header_row + 2):
        if not any(c not in (None, "") for c in row):
            continue
        problem = False
        try:
            check_out = parse_dmy(row[col["Check-out"]])
            check_in = parse_dmy(row[col["Check-in"]])
        except FormatError:
            check_out = check_in = None
            problem = True
        out.append(
            HistoryRow(
                row_no=offset,
                map_number=text(row[col["Number"]]),
                map_name=text(row[col["Name"]]),
                publisher_name=text(row[col["Publisher"]]),
                check_out=check_out,
                check_in=check_in,
                campaign=bool(text(row[col["Campaign"]])),
                date_problem=problem,
            )
        )
    return out
