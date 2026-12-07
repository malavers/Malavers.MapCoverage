"""Insight pack: the only thing ever shown to an AI (brief section 9). Opens coverage.db only.

Phase 0 form: data limits and counts by group label, so the canary test covers a real pack. Phase 5 adds metrics,
rule-based flags and confirmed reasons.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def write_insight_pack(coverage_path: Path, out_path: Path, group_reliable_from: str) -> Path:
    conn = sqlite3.connect(coverage_path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        as_of = conn.execute("SELECT max(data_as_of) FROM data_loads").fetchone()[0]
        groups = conn.execute(
            """
            SELECT coalesce(l.label, 'No group recorded'), count(*)
            FROM assignments a LEFT JOIN group_labels l ON l.group_key = 'SAT-' || a.group_no
            WHERE a.group_no IS NOT NULL GROUP BY 1 ORDER BY 1
            """
        ).fetchall()
        review = conn.execute("SELECT count(*) FROM assignments WHERE status = 'needs_review'").fetchone()[0]
    finally:
        conn.close()
    pack = {
        "data_as_of": as_of,
        "limits": {"group_data_starts": group_reliable_from, "basis_labels": ["confirmed", "assumed", "unknown"]},
        "checkouts_by_group": dict(groups),
        "rows_needing_review": review,
        "flags": [],
        "confirmed_reasons": [],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(pack, indent=2), encoding="utf-8")
    return out_path
