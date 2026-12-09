"""Phase 1 import: preview writes nothing, apply is idempotent and diff-based, files are deleted once imported."""

import os
import sqlite3
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from openpyxl import Workbook

from core.demo.exports import write_all, write_groups, write_history
from core.demo.world import build_world
from core.ingest.pipeline import apply_import, find_exports, preview_import


@pytest.fixture
def env(tmp_path: Path):
    world = build_world()
    inbox = tmp_path / "identity" / "inbox"
    write_all(world, inbox)
    return {
        "world": world,
        "inbox": inbox,
        "identity": tmp_path / "identity",
        "coverage": tmp_path / "project" / "coverage.db",
    }


def _files(env):
    files, blocked, _ = find_exports(env["inbox"])
    assert blocked == []
    return files


def _preview(env, files=None):
    files = files or _files(env)
    return preview_import(
        files, env["identity"], env["coverage"], reliable_from=env["world"].reliable_from, as_of=env["world"].as_of
    )


def _apply(env, files=None, as_of=None, delete=False):
    files = files or _files(env)
    return apply_import(
        files,
        env["identity"],
        env["coverage"],
        reliable_from=env["world"].reliable_from,
        as_of=as_of or env["world"].as_of,
        delete_files=delete,
    )


def _count(env, sql: str) -> int:
    conn = sqlite3.connect(env["coverage"])
    try:
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


def test_find_exports_sorts_by_content(env):
    (env["inbox"] / "notes.txt").write_text("hello", encoding="utf-8")
    files, blocked, notes = find_exports(env["inbox"])
    assert blocked == [] and files.history and files.status and files.groups and len(files.schedules) == 1
    assert notes == ["notes.txt is not an export; it stays in the inbox."]


def test_two_history_files_are_blocked(env):
    write_history(env["world"], env["inbox"]).rename(env["inbox"] / "second.xlsx")
    write_history(env["world"], env["inbox"])
    _, blocked, _ = find_exports(env["inbox"])
    assert blocked and "map history" in blocked[0]


def test_preview_writes_nothing(env):
    preview = _preview(env)
    assert preview.blocked == [] and preview.changed
    assert preview.source("history").counts["added"] == len(env["world"].history) - 1  # duplicate copy ignored
    assert preview.source("groups").counts["joined"] == 30
    assert preview.new_people >= 30 and preview.unmatched_names >= 8
    assert preview.pending == 1  # the synthetic world plants one check-out newer than the history
    assert _count(env, "SELECT count(*) FROM data_loads") == 0
    assert _count(env, "SELECT count(*) FROM publishers") == 0
    assert not list(env["identity"].glob("*.db"))  # no people minted, no identity file created


def test_apply_matches_preview_then_reimport_changes_nothing(env):
    preview = _preview(env)
    first = _apply(env)
    assert first.applied and first.blocked == []
    assert [s.counts for s in first.sources] == [s.counts for s in preview.sources]
    rows = _count(env, "SELECT count(*) FROM assignments")
    assert rows == len(env["world"].history) - 1  # the planted duplicate's copy is ignored (yellow)
    assert _count(env, "SELECT count(*) FROM pending_from_status") == 1

    again = _apply(env)
    assert not again.changed and again.new_people == 0
    assert _count(env, "SELECT count(*) FROM assignments") == rows
    assert _count(env, "SELECT count(*) FROM group_membership") == 30
    assert _count(env, "SELECT count(*) FROM group_labels WHERE group_key LIKE 'SAT-%'") == len(
        env["world"].group_numbers
    )
    assert _count(env, "SELECT count(*) FROM data_loads") == 8  # data as of still moves on


def test_files_are_deleted_once_imported(env):
    (env["inbox"] / "notes.txt").write_text("hello", encoding="utf-8")
    result = _apply(env, delete=True)
    assert len(result.deleted) == 4
    assert [p.name for p in env["inbox"].iterdir()] == ["notes.txt"]


def test_group_moves_are_dated_rows(env):
    _apply(env)
    world = env["world"]
    mover = next(p for p in world.people if p.group_no == 1)
    leaver = next(p for p in world.people if p.group_no == 2)
    people = [
        replace(p, group_no=2) if p is mover else replace(p, group_no=None) if p is leaver else p for p in world.people
    ]
    later = world.as_of + timedelta(days=7)
    write_groups(replace(world, people=people), env["inbox"])
    files, _, _ = find_exports(env["inbox"])
    result = _apply(env, files=replace(files, history=None, status=None, schedules=()), as_of=later)
    assert result.source("groups").counts == {"joined": 0, "moved": 1, "role_changed": 0, "left": 1}
    assert _count(env, "SELECT count(*) FROM group_membership WHERE valid_to IS NOT NULL") == 2
    assert _count(env, f"SELECT count(*) FROM group_membership WHERE valid_from = '{later}'") == 1


def test_older_file_is_refused(env):
    _apply(env)
    result = _apply(env, as_of=env["world"].as_of - timedelta(days=30))
    assert result.blocked and "older than the one already imported" in result.blocked[0]
    assert not result.applied


def test_history_missing_many_rows_is_refused(env):
    _apply(env)
    world = env["world"]
    write_history(replace(world, history=world.history[: len(world.history) // 2]), env["inbox"])
    result = _preview(env)
    assert result.blocked and "date filter" in result.blocked[0]


def _schedule(folder: Path, name: str, monday: date, leaders: dict[str, str], when: float) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.append(["Day", "Date", "Time", "Description", "Conductor"])
    days = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Sunday": 6}
    for day, offset in days.items():
        on = monday + timedelta(days=offset)
        ws.append([day, f"{on.day} {on.strftime('%B')} {on.year}", "9:00", "Field Service", leaders.get(day, "")])
    path = folder / name
    wb.save(path)
    os.utime(path, (when, when))
    return path


def test_schedules_carry_forward_in_any_order(tmp_path: Path):
    identity, coverage, inbox = tmp_path / "identity", tmp_path / "project" / "coverage.db", tmp_path / "in"
    inbox.mkdir()
    start = date(2026, 11, 2)
    same = {"Monday": "Leader Alpha", "Sunday": "Leader Beta"}
    weeks = [
        _schedule(inbox, "w3.xlsx", start + timedelta(weeks=2), {"Monday": "Leader Gamma"}, 3e9),
        _schedule(inbox, "w1.xlsx", start, same, 1e9),
        _schedule(inbox, "w2.xlsx", start + timedelta(weeks=1), same, 2e9),
    ]
    files, _, _ = find_exports(inbox)
    assert len(files.schedules) == 3
    result = apply_import(files, identity, coverage, reliable_from=start, delete_files=False)
    assert result.source("schedule").counts == {"new_days": 18, "changed_days": 0}
    conn = sqlite3.connect(coverage)
    mondays = conn.execute(
        "SELECT valid_from, valid_to FROM day_leaders WHERE service_day = 'Mon' ORDER BY valid_from"
    ).fetchall()
    sundays = conn.execute("SELECT count(*), count(publisher_id) FROM day_leaders WHERE service_day = 'Sun'").fetchone()
    conn.close()
    assert mondays == [("2026-11-02", "2026-11-15"), ("2026-11-16", None)]  # Alpha twice, then Gamma
    assert sundays == (3, 2)  # each Sunday its own row; the third has no conductor and is not filled
    again = apply_import(files, identity, coverage, reliable_from=start, delete_files=False)
    assert not again.changed
    for week in weeks:
        assert week.exists()


def test_handovers_become_map_notes(tmp_path: Path):
    from core.demo.exports import write_history
    from core.demo.world import Checkout

    world = build_world()
    first = next(c for c in world.history if c.check_in and not c.campaign)
    other = next(p for p in world.people if p.key != first.person_key and not p.former)
    handover = replace(first, check_out=first.check_in, check_in=None, person_key=other.key, written_name=None)
    later_maps = [c for c in world.history if c.map_number == first.map_number and c.check_out >= first.check_in]
    history = [c for c in world.history if c not in later_maps] + [handover]
    assert isinstance(handover, Checkout)
    inbox = tmp_path / "in"
    inbox.mkdir()
    write_history(replace(world, history=history), inbox)
    files, _, _ = find_exports(inbox)
    identity, coverage = tmp_path / "identity", tmp_path / "project" / "coverage.db"
    result = apply_import(
        files, identity, coverage, reliable_from=world.reliable_from, as_of=world.as_of, delete_files=False
    )
    assert result.source("history").facts["handovers"] >= 1
    conn = sqlite3.connect(coverage)
    notes = conn.execute(
        "SELECT annotation_id, scope_key, date_from FROM annotations WHERE trigger = 'handover'"
    ).fetchall()
    conn.close()
    assert (first.map_number, first.check_in.isoformat()) in {(n[1], n[2]) for n in notes}
    apply_import(files, identity, coverage, reliable_from=world.reliable_from, as_of=world.as_of, delete_files=False)
    conn = sqlite3.connect(coverage)
    again = conn.execute(
        "SELECT annotation_id, scope_key, date_from FROM annotations WHERE trigger = 'handover'"
    ).fetchall()
    conn.close()
    assert again == notes  # re-import keeps the same notes


def test_name_choices_apply_at_the_next_history_import(env):
    from core.ingest.names import names_to_match, save_choices

    no_person = "SELECT count(*) FROM assignments WHERE publisher_id IS NULL AND checkout_role IS NULL"
    first = _apply(env)
    before = _count(env, no_person)
    listed = names_to_match(env["identity"])
    assert len(listed.rows) == first.unmatched_names >= 8 and listed.members
    role, moved, later = listed.rows[:3]
    choices = {role["key"]: "role:co", moved["key"]: "moved", later["key"]: "", 999: "role:co"}
    saved, problems = save_choices(env["identity"], choices)
    assert saved == 2 and problems == ["Row 999: unknown unmatched-name key."]

    again = _apply(env)
    assert again.unmatched_names == first.unmatched_names - 2
    assert _count(env, "SELECT count(*) FROM assignments WHERE checkout_role = 'co'") == role["rows"]
    assert (
        _count(env, "SELECT count(*) FROM assignments WHERE checkout_role IS NOT NULL AND publisher_id IS NOT NULL")
        == 0
    )
    assert _count(env, no_person) == before - role["rows"] - moved["rows"]
    after = names_to_match(env["identity"])
    assert len(after.rows) == len(listed.rows) - 2 and len(after.moved) == 1  # a moved person is a merge target


def test_a_moved_person_on_the_groups_page_again_has_moved_back(env):
    from core.ingest.names import names_to_match, save_choices

    _apply(env)
    world = env["world"]
    first_former = next(p for p in world.people if p.former)
    key = next(r["key"] for r in names_to_match(env["identity"]).rows if r["name"] == first_former.name)
    assert save_choices(env["identity"], {key: "moved"}) == (1, [])
    assert len(names_to_match(env["identity"]).moved) == 1

    people = [replace(p, group_no=1, former=False) if p.key == first_former.key else p for p in world.people]
    for f in env["inbox"].iterdir():
        if f.suffix == ".html":
            f.unlink()
    write_groups(replace(world, people=people), env["inbox"])
    preview = _preview(env)
    assert preview.moved_back == 1 and "moved back: 1" in preview.summary_text()
    assert len(names_to_match(env["identity"]).moved) == 1  # a preview changes nothing
    assert _apply(env).moved_back == 1
    assert names_to_match(env["identity"]).moved == []


def test_row_decisions_change_what_is_imported(env):
    from core.ingest.decisions import problem_key, save_decisions
    from core.ingest.history_checks import YELLOW, folder_problems

    _apply(env)
    rows = _count(env, "SELECT count(*) FROM assignments")
    copy = next(p for p in folder_problems(env["inbox"]) if p.kind == "duplicate" and p.severity == YELLOW)
    excluded = "SELECT count(*) FROM assignments WHERE data_flag = 'excluded' AND status = 'needs_review'"

    save_decisions(env["coverage"], {problem_key(copy): "keep_both"})
    _apply(env)
    assert _count(env, "SELECT count(*) FROM assignments") == rows + 1  # the copy is counted too
    save_decisions(env["coverage"], {problem_key(copy): "exclude"})
    _apply(env)
    assert _count(env, "SELECT count(*) FROM assignments") == rows and _count(env, excluded) == 1
    save_decisions(env["coverage"], {problem_key(copy): "accept"})
    _apply(env)
    assert _count(env, excluded) == 0
