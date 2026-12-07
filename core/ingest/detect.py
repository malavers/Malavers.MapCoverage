"""Recognise an export by its content (brief section 4): which of the four sources a file is, or None.

Strict on purpose: a spreadsheet must have the expected sheet and every expected heading; a web page must read as at
least two "Group N" lists with people in them. Anything else is not an export. Values are never returned.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from core.ingest import groups_html, history, schedule, status

SPREADSHEET = {".xlsx", ".xlsm"}
WEB_PAGE = {".html", ".htm"}
MAX_BYTES = 25 * 1024 * 1024
LABELS = {"history": "Map history", "status": "Map status", "schedule": "Weekly schedule", "groups": "Saturday groups"}


def _has_headings(ws, headings: tuple[str, ...]) -> bool:
    for row in ws.iter_rows(min_row=1, max_row=10, values_only=True):
        cells = {str(c).strip() for c in row if c is not None}
        if set(headings) <= cells:
            return True
    return False


def detect_kind(path: Path) -> str | None:
    suffix = path.suffix.lower()
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        if suffix in SPREADSHEET:
            wb = load_workbook(path, read_only=True, data_only=True)
            try:
                if "Map-History" in wb.sheetnames and _has_headings(wb["Map-History"], history.HEADINGS):
                    return "history"
                if "Maps" in wb.sheetnames and _has_headings(wb["Maps"], status.HEADINGS):
                    return "status"
                if any(_has_headings(wb[name], schedule.HEADINGS) for name in wb.sheetnames):
                    return "schedule"
            finally:
                wb.close()
        elif suffix in WEB_PAGE:
            groups = groups_html.parse_groups(path)
            if len(groups) >= 2 and all(groups.values()):
                return "groups"
    except Exception:  # noqa: BLE001 - anything unreadable is simply not an export
        return None
    return None
