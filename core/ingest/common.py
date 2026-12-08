"""Shared parsing helpers. Errors name a sheet, row or heading, never a cell value."""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

_DMY = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})")


class FormatError(ValueError):
    """The file does not look like the brief describes. Stop and ask before adapting the parser (brief 4a)."""


def parse_dmy(value: object) -> date | None:
    """d/m/yyyy text (as exported), or an Excel date cell. Blank gives None; anything else raises FormatError."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    match = _DMY.match(str(value))
    if not match:
        raise FormatError("a date cell is not d/m/yyyy")
    day, month, year = (int(g) for g in match.groups())
    return date(year, month, day)


_MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        start=1,
    )
}
_DAY_MONTH_YEAR = re.compile(r"^\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s*$")


def parse_long_date(value: object) -> date | None:
    """'2 November 2026' (the weekly schedule export), or d/m/yyyy, or an Excel date cell. Blank gives None."""
    match = _DAY_MONTH_YEAR.match(value) if isinstance(value, str) else None
    if match is None:
        try:
            return parse_dmy(value)
        except FormatError:
            raise FormatError("a date cell is not 'd Month yyyy' or d/m/yyyy") from None
    month = _MONTHS.get(match.group(2).lower())
    if month is None:
        raise FormatError("a date cell has an unknown month name")
    return date(int(match.group(3)), month, int(match.group(1)))


def read_sheet(path: Path, sheet: str | None) -> list[tuple]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet is not None and sheet not in wb.sheetnames:
            raise FormatError(f"sheet {sheet!r} not found in {path.name}")
        ws = wb[sheet] if sheet is not None else wb.active
        return [tuple(row) for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def header_index(rows: list[tuple], expected: tuple[str, ...], where: str, search_rows: int = 5) -> tuple[int, dict]:
    """Find the header row (within the first few rows) holding every expected heading. Returns (row_no, columns)."""
    for row_no, row in enumerate(rows[:search_rows]):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if all(h in cells for h in expected):
            return row_no, {h: cells.index(h) for h in expected}
    raise FormatError(f"{where}: expected headings {list(expected)} not found in the first {search_rows} rows")


def text(value: object) -> str:
    return "" if value is None else str(value).strip()
