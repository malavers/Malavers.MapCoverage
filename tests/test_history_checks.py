"""History problems: flagged before reports, name-free, import continues (decisions log, 8 December 2026)."""

from datetime import date

from core.ingest.history import HistoryRow
from core.ingest.history_checks import find_handovers, find_problems
from core.ingest.status import StatusExport, StatusRow


def row(n, number, out, back, who="Pat Example", problem=False, campaign=False):
    return HistoryRow(n, number, f"Map {number}", who, out, back, campaign, problem)


def status(*in_maps):
    rows = [StatusRow(m, "Residential", f"Map {m}", "0", False, "", None, None) for m in in_maps]
    return StatusExport(rows, date(2026, 12, 7))


def kinds(problems):
    return sorted((p.kind, p.row_no) for p in problems)


def test_clean_history_has_no_problems():
    rows = [row(3, "05", date(2026, 1, 1), date(2026, 2, 1)), row(4, "05", date(2026, 2, 1), None)]
    assert find_problems(rows, status()) == []


def test_each_kind_is_flagged_with_its_row():
    rows = [
        row(3, "05", date(2026, 3, 1), date(2026, 2, 1)),  # backwards
        row(4, "06", date(2026, 1, 1), date(2026, 2, 1)),
        row(5, "06", date(2026, 1, 1), date(2026, 2, 1)),  # duplicate
        row(6, "07", date(2026, 1, 1), None),  # overlap: out again before returned
        row(7, "07", date(2026, 3, 1), date(2026, 4, 1)),
        row(8, "08", date(2027, 1, 1), None),  # future (after the export date)
        row(9, "09", None, None, problem=True),  # unreadable
        row(10, "10", date(2026, 5, 1), None),  # open, but status says in
    ]
    found = find_problems(rows, status("10"))
    assert kinds(found) == [
        ("backwards", 3),
        ("duplicate", 5),
        ("future", 8),
        ("open_but_in", 10),
        ("overlap", 6),
        ("unreadable", 9),
    ]
    assert all(p.fix for p in found)
    overlap = next(p for p in found if p.kind == "overlap")
    assert overlap.next_row == 7 and "row 7" in overlap.fix


def test_problems_carry_no_names():
    found = find_problems([row(3, "05", date(2026, 3, 1), date(2026, 2, 1), who="Secret Person")], None)
    assert "Secret" not in repr(found)


def test_campaign_lending_during_a_regular_check_out_is_not_an_overlap():
    rows = [
        row(71, "03", date(2024, 1, 19), date(2024, 4, 30)),
        row(72, "03", date(2024, 3, 10), date(2024, 3, 20), campaign=True),
    ]
    assert find_problems(rows, status()) == []
    rows.append(row(73, "03", date(2024, 3, 15), date(2024, 3, 25), campaign=True))  # campaign clashes with campaign
    assert kinds(find_problems(rows, status())) == [("overlap", 72)]


def test_handover_is_same_day_swap_to_someone_else():
    d = date(2026, 3, 10)
    rows = [
        row(3, "05", date(2026, 3, 1), d, who="Pat Example"),
        row(4, "05", d, date(2026, 3, 20), who="Sam Sample"),  # handed over mid-way: not a return
        row(5, "06", date(2026, 3, 1), d, who="Pat Example"),
        row(6, "06", d, None, who="pat  example"),  # same person (spelling aside): a return and re-check-out
        row(7, "07", date(2026, 3, 1), d, who="Pat Example"),
        row(8, "07", d, None, who="Sam Sample", campaign=True),  # regular to campaign: never a handover
        row(9, "08", date(2026, 3, 1), d, who="Pat Example", campaign=True),
        row(10, "08", d, None, who="Sam Sample"),  # campaign to regular: never a handover
        row(11, "09", date(2026, 3, 1), d, who="Pat Example", campaign=True),
        row(12, "09", d, None, who="Sam Sample", campaign=True),  # campaign to campaign: a handover
    ]
    assert set(find_handovers(rows)) == {3, 11}
    assert find_problems(rows, status()) == []  # a corrected handover is not a problem


def test_overlap_by_another_person_suggests_the_handover_fix():
    rows = [
        row(3, "05", date(2026, 3, 1), date(2026, 3, 15), who="Pat Example"),
        row(4, "05", date(2026, 3, 10), None, who="Sam Sample"),
    ]
    (problem,) = find_problems(rows, status())
    assert problem.kind == "overlap" and problem.person_changed and problem.severity == "yellow"
    assert find_handovers(rows) == {3: date(2026, 3, 10)}  # used as a handover on the next check-out date
    assert "Used as a handover" in problem.fix and "Pat" not in problem.fix and "Sam" not in problem.fix


def test_overlap_by_the_same_person_is_red():
    rows = [
        row(3, "05", date(2026, 3, 1), date(2026, 3, 15)),
        row(4, "05", date(2026, 3, 10), None),
    ]
    (problem,) = find_problems(rows, status())
    assert problem.severity == "red" and "Not used until" in problem.fix
    assert find_handovers(rows) == {}
