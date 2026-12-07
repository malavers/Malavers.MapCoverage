"""Synthetic world, look-alike exports and make-demo. All names are invented."""

from datetime import date, timedelta
from pathlib import Path

import pytest
from openpyxl import load_workbook

from core.db import connect
from core.demo.exports import dmy, write_all
from core.demo.make_demo import DemoError, make_demo
from core.demo.world import CANARY_NAMES, build_world


@pytest.fixture(scope="module")
def world():
    return build_world()


def test_world_is_deterministic(world):
    again = build_world()
    assert [(c.map_number, c.check_out, c.check_in) for c in again.history] == [
        (c.map_number, c.check_out, c.check_in) for c in world.history
    ]


def test_world_shape_matches_the_brief(world):
    in_coverage = [m for m in world.maps if m.in_coverage]
    assert len(in_coverage) == 68 and len(world.maps) == 70
    assert 900 <= len(world.history) <= 1500
    out_now = {c.map_number for c in world.history if c.check_in is None}
    assert 5 <= len(out_now) <= 30
    assert world.group_numbers == [1, 2, 3, 4, 5]
    assert all(world.leaders[d] is not None for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sun"))
    assert sum(1 for c in world.history if c.check_in and c.check_in < c.check_out) == 3


def test_sunday_leader_rotates_weekly(world):
    sundays = [date(2026, 11, 8) + timedelta(weeks=i) for i in range(len(world.sunday_rota))]
    assert len(world.sunday_rota) == 3
    assert {world.sunday_leader(d) for d in sundays} == set(world.sunday_rota)


def test_make_demo_stores_one_sunday_leader_row_per_week(tmp_path: Path):
    conn = connect(make_demo(tmp_path / "coverage.db"))
    rows = conn.execute("SELECT valid_from, valid_to FROM day_leaders WHERE service_day = 'Sun'").fetchall()
    assert len(rows) >= 50 and all(r["valid_from"] == r["valid_to"] for r in rows)
    weekday_rows = conn.execute("SELECT count(*) FROM day_leaders WHERE service_day <> 'Sun'").fetchone()[0]
    assert weekday_rows == 5
    conn.close()


def test_canaries_are_in_groups_and_history(world):
    by_name = {p.name: p for p in world.people}
    for canary in CANARY_NAMES:
        assert by_name[canary].group_no is not None
    used = {world.person(c.person_key).name for c in world.history}
    assert set(CANARY_NAMES) <= used


def test_former_members_only_before_the_reliable_window(world):
    for c in world.history:
        if world.person(c.person_key).former:
            assert c.check_out < world.reliable_from


def test_exports_have_the_briefed_layout(world, tmp_path: Path):
    files = write_all(world, tmp_path)

    history = load_workbook(files["history"])
    assert history.sheetnames == ["Map-History", "S-13"]
    rows = list(history["Map-History"].iter_rows(values_only=True))
    assert rows[1] == ("Number", "Name", "Publisher", "Check-out", "Check-in", "Campaign")
    assert len(rows) - 2 == len(world.history)
    assert all(isinstance(r[3], str) and r[3].count("/") == 2 for r in rows[2:])

    status = list(load_workbook(files["status"])["Maps"].iter_rows(values_only=True))
    assert status[1][0] == "Map No." and status[-1][0].startswith("Report Generated:")
    assert len(status) - 3 == 70
    pending_row = next(r for r in status if r[0] == world.pending.map_number)
    assert pending_row[5] == "X" and pending_row[7] == dmy(world.pending.check_out)
    newest_in_history = max(c.check_out for c in world.history if c.map_number == world.pending.map_number)
    assert world.pending.check_out > newest_in_history  # so the importer can detect it as pending

    schedule = list(load_workbook(files["schedule"]).active.iter_rows(values_only=True))
    assert [r[0] for r in schedule[1:]] == ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Sunday"]

    html = files["groups"].read_text(encoding="utf-8")
    assert all(f"Group {n}" in html for n in range(1, 6)) and "[Servant]" in html
    assert all(canary in html for canary in CANARY_NAMES)


def test_make_demo_builds_a_name_free_db(tmp_path: Path, world):
    target = make_demo(tmp_path / "demo" / "coverage.db")
    conn = connect(target)
    assert conn.execute("SELECT count(*) FROM maps").fetchone()[0] == 70
    assert conn.execute("SELECT count(*) FROM assignments").fetchone()[0] == len(world.history)
    ids = [r[0] for r in conn.execute("SELECT publisher_id FROM publishers")]
    assert ids and all(i.startswith("D") and len(i) == 7 for i in ids)
    assert (
        conn.execute(
            "SELECT count(*) FROM assignments WHERE check_out < '2025-12-07' AND group_no IS NOT NULL"
        ).fetchone()[0]
        == 0
    )
    conn.close()

    raw = target.read_bytes()
    every_name = {p.name for p in world.people} | {p.variant for p in world.people if p.variant}
    for name in every_name:
        for encoding in ("utf-8", "utf-16-le"):
            assert name.encode(encoding) not in raw, "a synthetic name reached the demo coverage.db"


def test_make_demo_refuses_to_overwrite_or_hit_the_real_db(tmp_path: Path):
    target = make_demo(tmp_path / "coverage.db")
    with pytest.raises(DemoError, match="exists"):
        make_demo(target)
    make_demo(target, force=True)
    with pytest.raises(DemoError, match="real coverage.db"):
        make_demo(tmp_path / "other.db", real_coverage=tmp_path / "other.db")
