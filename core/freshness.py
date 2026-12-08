"""'Data as of' for every screen and report (brief section 4): the latest load per source, from coverage.db only."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SOURCES = (("history", "Map history"), ("status", "Map status"), ("schedule", "Weekly schedule"), ("groups", "Groups"))


@dataclass(frozen=True)
class SourceFreshness:
    source_type: str
    label: str
    data_as_of: date | None
    loaded_at: str | None
    stale: bool  # older than the freshness limit, or never loaded


@dataclass(frozen=True)
class Freshness:
    db_exists: bool
    sources: list[SourceFreshness]
    demo_as_of: date | None = None  # set when the db was built by make-demo
    history_problems: int = 0  # problems in the latest history load: reports carry a warning while > 0

    @property
    def overall(self) -> date | None:
        """The oldest of the loaded sources: the honest 'data as of' for anything that combines them."""
        if self.demo_as_of:
            return self.demo_as_of
        dates = [s.data_as_of for s in self.sources if s.data_as_of]
        return min(dates) if dates else None

    @property
    def any_stale(self) -> bool:
        return self.demo_as_of is None and any(s.stale for s in self.sources)


def read_freshness(db_path: Path, limit_days: int, today: date | None = None) -> Freshness:
    today = today or date.today()
    if not db_path.is_file():
        return Freshness(False, [SourceFreshness(t, label, None, None, True) for t, label in SOURCES])
    conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        rows = {
            r[0]: (r[1], r[2])
            for r in conn.execute(
                "SELECT source_type, max(data_as_of), max(loaded_at) FROM data_loads GROUP BY source_type"
            )
        }
        columns = {r[1] for r in conn.execute("PRAGMA table_info(history_problems)")}
        has_problems = bool(columns)
        red_only = "severity = 'red' AND " if "severity" in columns else ""
        problems = (
            conn.execute(
                f"SELECT count(*) FROM history_problems WHERE {red_only}load_id = "
                "(SELECT max(load_id) FROM data_loads WHERE source_type = 'history')"
            ).fetchone()[0]
            if has_problems
            else 0
        )
    finally:
        conn.close()
    sources = []
    for source_type, label in SOURCES:
        as_of_text, loaded_at = rows.get(source_type, (None, None))
        as_of = date.fromisoformat(as_of_text) if as_of_text else None
        stale = as_of is None or (today - as_of).days > limit_days
        sources.append(SourceFreshness(source_type, label, as_of, loaded_at, stale))
    demo = rows.get("demo", (None, None))[0]
    return Freshness(True, sources, date.fromisoformat(demo) if demo else None, problems)
