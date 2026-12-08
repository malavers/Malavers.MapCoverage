"""explore-campaigns: runs on the synthetic exports and prints no person (decisions log, 8 December 2026)."""

from core.demo.exports import write_all
from core.demo.world import build_world
from core.explore_campaigns import periods, run


def test_runs_on_synthetic_exports_without_names(tmp_path):
    world = build_world()
    write_all(world, tmp_path)
    out = run(tmp_path)
    for section in ("A. ", "B. ", "C. ", "D. ", "E. "):
        assert section in out
    for person in world.people:
        assert person.name not in out


def test_gap_starts_a_new_campaign():
    from datetime import date

    from core.ingest.history import HistoryRow

    def r(day):
        return HistoryRow(3, "05", "Map 05", "x", day, None, True)

    rows = [r(date(2024, 3, 1)), r(date(2024, 3, 20)), r(date(2024, 6, 1))]
    assert [len(p) for p in periods(rows, 30)] == [2, 1]
