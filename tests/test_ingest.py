"""Parsers against the synthetic look-alike exports. Invented names only."""

from pathlib import Path

import pytest

from core.demo.exports import write_all
from core.demo.world import CANARY_NAMES, build_world
from core.ingest.common import FormatError, parse_dmy
from core.ingest.groups_html import parse_groups
from core.ingest.history import parse_history
from core.ingest.schedule import parse_schedule
from core.ingest.status import parse_status
from core.logs import add_file_log, get_logger


@pytest.fixture(scope="module")
def world():
    return build_world()


@pytest.fixture(scope="module")
def files(world, tmp_path_factory):
    return write_all(world, tmp_path_factory.mktemp("inbox"))


def test_parse_dmy():
    assert parse_dmy("3/11/2026").isoformat() == "2026-11-03"
    assert parse_dmy("") is None and parse_dmy(None) is None
    with pytest.raises(FormatError):
        parse_dmy("2026-11-03")


def test_history(world, files):
    rows = parse_history(files["history"])
    assert len(rows) == len(world.history)
    assert sum(r.check_in is None for r in rows) == sum(c.check_in is None for c in world.history)
    assert {r.publisher_name for r in rows} >= set(CANARY_NAMES)


def test_status(world, files):
    export = parse_status(files["status"])
    assert len(export.rows) == 70 and export.generated_on == world.as_of
    assert {r.map_number for r in export.rows if not r.in_coverage} == {"01", "R00"}
    assert next(r for r in export.rows if r.map_number == world.pending.map_number).is_out


def test_schedule(world, files):
    rows = parse_schedule(files["schedule"])
    assert [r.service_day for r in rows] == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sun"]
    assert all(r.conductor_name for r in rows)


def test_groups_drop_role_tags(world, files):
    groups = parse_groups(files["groups"])
    assert sorted(groups) == [1, 2, 3, 4, 5]
    assert all(len(m) == 6 for m in groups.values())
    assert not any("[" in name for members in groups.values() for name in members)


def test_wrong_layout_is_a_format_error(tmp_path: Path):
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.title = "Map-History"
    wb.active.append(["Title"])
    wb.active.append(["Map", "Who", "Out", "In"])
    wb.save(tmp_path / "h.xlsx")
    with pytest.raises(FormatError) as err:
        parse_history(tmp_path / "h.xlsx")
    assert "Who" not in str(err.value)


def test_log_lines_with_a_known_name_are_withheld(tmp_path: Path):
    log_path = tmp_path / "app.log"
    handler = add_file_log(log_path, {"Zzyzx Testperson": "PAAAAAA"})
    try:
        get_logger().info("matched %s to map C-01", "Zzyzx Testperson")
        try:
            raise ValueError("bad row for zzyzx testperson")
        except ValueError:
            get_logger().exception("import failed")
        get_logger().info("history: 12 rows")
    finally:
        get_logger().removeHandler(handler)
        handler.close()
    text = log_path.read_text(encoding="utf-8")
    assert "zzyzx" not in text.lower()
    assert text.count("withheld") == 2 and "history: 12 rows" in text


# ---- layouts confirmed on the real exports (8 December 2026) -------------------------------------------------------


def test_schedule_dates_written_out_in_words():
    from datetime import date

    import pytest

    from core.ingest.common import FormatError, parse_long_date

    assert parse_long_date("2 November 2026") == date(2026, 11, 2)
    assert parse_long_date("16 december 2026") == date(2026, 12, 16)
    assert parse_long_date("2/11/2026") == date(2026, 11, 2)
    assert parse_long_date("") is None
    with pytest.raises(FormatError):
        parse_long_date("2 Novembre 2026")


def test_groups_labels_in_spans_not_headings(tmp_path):
    from core.ingest.groups_html import parse_groups

    page = tmp_path / "g.html"
    page.write_text(
        "<html><body><nav><span>Group 9 menu</span></nav>"
        + "".join(
            f'<div class="container"><div class="row"><div class="col"><span class="fw-bold">Group {g}</span></div>'
            f'</div><div class="row"><span>Pat Example{g} [Servant]</span></div>'
            f'<div class="row"><span>Lee Sample{g}</span><svg><text>x</text></svg></div></div>'
            for g in (1, 2)
        )
        + "</body></html>",
        encoding="utf-8",
    )
    assert parse_groups(page) == {1: ["Pat Example1", "Lee Sample1"], 2: ["Pat Example2", "Lee Sample2"]}
