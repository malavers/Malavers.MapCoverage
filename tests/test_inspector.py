"""inspect: name-free summary of raw exports (brief 4a). Synthetic files only, canary names included."""

import re
from pathlib import Path

import pytest
from openpyxl import Workbook

from core.demo.exports import write_all
from core.demo.world import CANARY_NAMES, build_world
from core.inspector import Masker, inspect_paths, main, person_shape, safe_text


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    world = build_world()
    inbox = tmp_path_factory.mktemp("inbox")
    write_all(world, inbox)
    names = {p.name for p in world.people} | {p.variant for p in world.people if p.variant}
    return inbox, names, inspect_paths([inbox])


def test_no_person_name_or_name_word_is_printed(demo):
    _, names, output = demo
    assert set(CANARY_NAMES) <= names
    for name in names:
        assert name.lower() not in output.lower()
        for word in re.findall(r"[^\W\d_]+", name):
            if len(word) >= 5:
                assert not re.search(rf"(?<!\w){re.escape(word)}(?!\w)", output, re.I), "a name word was printed"


def test_reports_each_file_kind_headings_and_checks(demo):
    _, _, output = demo
    assert "looks like: history" in output and "looks like: status" in output and "looks like: schedule" in output
    assert "headings on row 2: Number | Name | Publisher | Check-out | Check-in | Campaign" in output
    assert "footer: Report Generated: 5/12/2026 2:33:14 am" in output
    assert "people column:" in output and "Name-A" in output
    assert "parser: 5 groups" in output and "[Servant]" in output and "people; leaders: " in output
    assert "check-in before check-out" in output
    assert "history vs status:" in output
    assert "FAILED" not in output and "MISSING" not in output


def test_map_names_are_shown_in_full(demo):
    _, _, output = demo
    assert "City - Northvale 1;" in output  # map-name wording is what Phase 1 needs to see


def test_unexpected_layout_is_reported_without_values(tmp_path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Schedule"
    ws.append(["Prepared by Zzyzx Testperson for week 3"])  # title row with a name
    ws.append(["Day", "Date", "Leader", "Conductor", "Zed Notes"])  # missing Time and Description, extra heading
    ws.append(["Monday", "1/12/2026", "Qwilla Examplename", "Zzyzx Testperson", "ring Qwilla first"])
    wb.save(tmp_path / "week.xlsx")

    output = inspect_paths([tmp_path])
    assert "Zzyzx" not in output and "Testperson" not in output
    assert "Qwilla" not in output and "Examplename" not in output
    assert "MISSING expected headings: Time, Description" in output
    assert "Leader [not expected]" in output
    assert "parser: FAILED" in output
    assert "text(7 words" in output  # the title row, as a shape


def test_groups_page_in_another_layout_fails_without_content(tmp_path: Path):
    (tmp_path / "groups.html").write_text(
        "<html><body><p>Signed in as Zzyzx Testperson</p><table><tr><td>Qwilla Examplename</td></tr></table>"
        "</body></html>",
        encoding="utf-8",
    )
    output = inspect_paths([tmp_path])
    assert "'Group N' texts found: 0" in output and "parser: FAILED" in output
    assert "Zzyzx" not in output and "Qwilla" not in output


def test_guard_masks_a_name_that_slips_into_the_output():
    masker = Masker()
    masker.remember("Zzyzx Testperson")
    text, hits = masker.guard("heading: Testperson | Zzyzx Testperson")
    assert "Testperson" not in text and hits == 2


def test_shapes_hide_the_text():
    assert person_shape("Testperson, Zzyzx (Jnr)") == "3 words, comma, brackets"
    assert safe_text("Map History") == "Map History"
    assert safe_text("Report Generated: 5/12/2026 9:14 AM") == "Report Generated: 5/12/2026 9:14 AM"
    assert "Zzyzx" not in safe_text("Zzyzx Testperson's maps")


def test_other_files_are_skipped_and_missing_paths_refused(tmp_path: Path, capsys):
    (tmp_path / "notes.txt").write_text("Zzyzx Testperson")
    assert "skipped" in inspect_paths([tmp_path]) and "Zzyzx" not in inspect_paths([tmp_path])
    assert main([str(tmp_path / "nope")]) == 1
    assert "not found: nope" in capsys.readouterr().out


def test_missing_inbox_is_created(tmp_path: Path, monkeypatch, capsys):
    from dataclasses import replace

    import core.config as config

    base = config.load_config(config.PROJECT_ROOT / "config.example.toml")
    monkeypatch.setattr(config, "load_config", lambda: replace(base, private_dir=tmp_path / "p"))
    assert main([]) == 0
    assert (tmp_path / "p" / "inbox").is_dir() and "created the inbox" in capsys.readouterr().out


def test_role_words_and_map_name_words_are_not_masked():
    from core.inspector import Masker

    masker = Masker()
    masker.remember("Circuit Overseer")  # a role title in a people column
    masker.remember("Pat Hillcrest")
    masker.allow_words("City: Hillcrest (Main St.)")
    text, hits = masker.guard("tags [Overseer] 3; map City: Hillcrest (Main St.); Pat Hillcrest; Circuit Overseer")
    assert "[Overseer] 3" in text and "City: Hillcrest" in text
    assert "Pat Hillcrest" not in text and "Circuit Overseer" not in text  # whole person values stay masked
    assert hits == 2
