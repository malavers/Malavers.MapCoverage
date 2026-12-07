"""Monthly PDF. Phase 0 form: a one-page draft so the canary test covers a real PDF; Phase 6 builds the layout.

The report is given only the coverage.db path. Before the file is kept, a leak check runs on it (brief section 11);
the caller supplies that check, so this module never needs the names.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

LeakCheck = Callable[[Path], bool]  # True when the file is clean


class ReportBlocked(RuntimeError):
    pass


def _open_read_only(coverage_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(coverage_path.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def build_report(coverage_path: Path, out_path: Path, leak_check: LeakCheck) -> Path:
    conn = _open_read_only(coverage_path)
    try:
        as_of = conn.execute("SELECT max(data_as_of) FROM data_loads").fetchone()[0] or "unknown"
        maps = conn.execute("SELECT count(*) FROM maps WHERE in_coverage = 1").fetchone()[0]
        by_group = conn.execute(
            """
            SELECT coalesce(l.label, 'No group recorded') AS label, count(*) AS n
            FROM assignments a
            LEFT JOIN group_labels l ON l.group_key = 'SAT-' || a.group_no
            WHERE a.group_no IS NOT NULL
            GROUP BY 1 ORDER BY 1
            """
        ).fetchall()
    finally:
        conn.close()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(out_path), pagesize=A4)
    y = 800
    for line in [
        "Map coverage: monthly report (draft)",
        f"Data as of {as_of}",
        f"Maps in coverage: {maps}",
        "Check-outs inside the group window, by group:",
        *[f"  {row['label']}: {row['n']}" for row in by_group],
    ]:
        pdf.drawString(60, y, line)
        y -= 18
    pdf.save()

    if not leak_check(out_path):
        out_path.unlink(missing_ok=True)
        raise ReportBlocked("the report contained a known name and was not saved.")
    return out_path
