"""Map status export: sheet Maps, title row, header on row 2, footer "Report Generated: ..." (brief section 4)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from core.ingest.common import header_index, parse_dmy, read_sheet, text

HEADINGS = ("Map No.", "Map Type", "Map Name", "Count", "In", "Out", "Assigned", "CheckOut", "CheckIn")
NOT_IN_COVERAGE = {"01", "R00"}  # combined phone/letters map and rural overview (brief section 4)
_GENERATED = re.compile(r"Report Generated:\s*(\S+)")


@dataclass(frozen=True)
class StatusRow:
    map_number: str
    map_type: str
    map_name: str
    count: str
    is_out: bool
    assigned_name: str  # a NAME when the map is out: only core.ingest.pipeline may look at it
    check_out: date | None
    check_in: date | None  # when out, this is the PREVIOUS return

    @property
    def in_coverage(self) -> bool:
        return self.map_number not in NOT_IN_COVERAGE


@dataclass(frozen=True)
class StatusExport:
    rows: list[StatusRow]
    generated_on: date | None


def parse_status(path: Path) -> StatusExport:
    rows = read_sheet(path, "Maps")
    header_row, col = header_index(rows, HEADINGS, "Maps")
    out, generated = [], None
    for row in rows[header_row + 1 :]:
        first = text(row[0]) if row else ""
        footer = next((text(c) for c in row if text(c).startswith("Report Generated")), None)
        if footer is not None:  # real export: in the Map Type column, Map No. blank (8 December 2026)
            match = _GENERATED.search(footer)
            generated = parse_dmy(match.group(1)) if match else None
            break
        if not first:
            continue
        out.append(
            StatusRow(
                map_number=first,
                map_type=text(row[col["Map Type"]]),
                map_name=text(row[col["Map Name"]]),
                count=text(row[col["Count"]]),
                is_out=text(row[col["Out"]]).upper() == "X",
                assigned_name=text(row[col["Assigned"]]),
                check_out=parse_dmy(row[col["CheckOut"]]),
                check_in=parse_dmy(row[col["CheckIn"]]),
            )
        )
    return StatusExport(out, generated)
