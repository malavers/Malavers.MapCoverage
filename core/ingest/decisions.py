"""Decisions for yellow and red history rows (decisions log, "Import review redesign"). Name-free.

A decision is remembered by its problem key (kind|map|check-out|check-in), so a history import, which reloads every
row, only asks about rows not decided before. The import applies them (pipeline._history):
  yellow "duplicate": accept = the copy is ignored; keep_both = both counted; exclude = left out of the numbers.
  yellow "overlap" (another person): accept = handover on the next check-out date; keep_as_entered = the dates as
      entered; exclude = left out.
  red: exclude = left out until fixed in Deckhand (red rows are never used as entered).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from core.db import open_coverage
from core.ingest.history_checks import RED, Problem

ACTIONS = {  # problem kind -> choices offered for a yellow row, first = the assumption
    "duplicate": [
        ("accept", "Accept: the copy is ignored"),
        ("keep_both", "Keep both (counted twice)"),
        ("exclude", "Exclude"),
    ],
    "overlap": [
        ("accept", "Accept: handover on the next check-out date"),
        ("keep_as_entered", "Keep dates as entered (both held it)"),
        ("exclude", "Exclude"),
    ],
}
RED_ACTIONS = [("exclude", "Exclude")]
# A possible map-name typo (card 2.5): a choice per flag, remembered for that exact name, so a name fixed in
# Deckhand arrives as a new name and is not asked about again unless it is still flagged.
MAP_NAME_ACTIONS = [("noted", "Noted: I'll fix it in Deckhand"), ("not_typo", "Not a typo")]


def name_flag_key(flag) -> str:
    return f"map_name|{flag.map_number}|{flag.name}"


def problem_key(p: Problem) -> str:
    def iso(d: date | None) -> str:
        return d.isoformat() if d else ""

    return f"{p.kind}|{p.map_number}|{iso(p.check_out)}|{iso(p.check_in)}"


def actions_for(p: Problem) -> list[tuple[str, str]]:
    return RED_ACTIONS if p.severity == RED else ACTIONS[p.kind]


def load_decisions(coverage_path: Path) -> dict[str, str]:
    """problem_key -> decision. Empty before the first import (viewing never creates the database)."""
    if not coverage_path.is_file():
        return {}
    conn = open_coverage(coverage_path)
    try:
        return {r[0]: r[1] for r in conn.execute("SELECT problem_key, decision FROM row_decisions")}
    finally:
        conn.close()


def prune_name_decisions(coverage_path: Path, flags: list) -> int:
    """Drop map-name decisions whose name a newer import no longer flags (Michael, 9 December 2026).
    Only call with the flags of an import that included a status or history. Returns how many went."""
    keep = {name_flag_key(f) for f in flags}
    conn = open_coverage(coverage_path)
    try:
        with conn:
            stale = [
                r[0] for r in conn.execute("SELECT problem_key FROM row_decisions WHERE problem_key LIKE 'map_name|%'")
            ]
            gone = [k for k in stale if k not in keep]
            conn.executemany("DELETE FROM row_decisions WHERE problem_key = ?", [(k,) for k in gone])
        return len(gone)
    finally:
        conn.close()


def save_decisions(coverage_path: Path, decisions: dict[str, str], on: date | None = None) -> None:
    conn = open_coverage(coverage_path)
    try:
        with conn:
            conn.executemany(
                "INSERT INTO row_decisions (problem_key, decision, decided_on) VALUES (?, ?, ?) "
                "ON CONFLICT (problem_key) DO UPDATE SET "
                "decision = excluded.decision, decided_on = excluded.decided_on",
                [(k, v, (on or date.today()).isoformat()) for k, v in decisions.items()],
            )
    finally:
        conn.close()
