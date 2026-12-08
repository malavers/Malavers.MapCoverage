"""The canary end-to-end test (brief 2a item 8). Must pass before any real data is loaded.

Synthetic exports holding invented names (four unmistakable canaries plus every other fake person) go through the
import, the report and the insight pack. Afterwards no name may appear anywhere in the project-side output
(coverage.db tables and bytes, logs, the PDF, the pack); only the inbox and the identity database may hold them.
Phase 1 and Phase 6 make the import and report fuller; this test keeps covering them.
"""

from pathlib import Path

import pytest

from core.demo.exports import write_all
from core.demo.world import CANARY_NAMES, build_world
from core.ingest.pipeline import ExportFiles, import_exports
from core.insights import write_insight_pack
from core.leakscan import scan
from core.logs import add_file_log, get_logger
from core.report.pdf import ReportBlocked, build_report


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("canary")
    world = build_world()
    identity_dir = tmp / "identity"  # outside the "project" folder, like the real layout
    inbox = identity_dir / "inbox"
    project = tmp / "project"
    files = write_all(world, inbox)

    names = {p.name: f"synthetic-{p.key}" for p in world.people}  # a variant spelling shares its person's label
    names |= {p.variant: f"synthetic-{p.key}" for p in world.people if p.variant}
    canary_labels = {names[c] for c in CANARY_NAMES}

    coverage = project / "data" / "coverage.db"
    log_path = project / "logs" / "import.log"
    summary = import_exports(
        ExportFiles(**files),
        identity_dir,
        coverage,
        as_of=world.as_of,
        reliable_from=world.reliable_from,
        log_path=log_path,
    )
    # A careless log line after import must be withheld too.
    handler = add_file_log(log_path, names)
    try:
        get_logger().warning("could not match %s", CANARY_NAMES[0])
    finally:
        get_logger().removeHandler(handler)
        handler.close()

    def leak_check(path: Path) -> bool:
        return scan([path], names).clean

    build_report(coverage, project / "reports" / "monthly.pdf", leak_check)
    write_insight_pack(coverage, project / "insight-pack.json", world.reliable_from.isoformat())
    return {
        "world": world,
        "summary": summary,
        "names": names,
        "canary_labels": canary_labels,
        "project": project,
        "inbox": inbox,
        "identity_dir": identity_dir,
        "coverage": coverage,
        "leak_check": leak_check,
    }


def test_import_really_ran(run):
    summary, world = run["summary"], run["world"]
    assert summary.assignments == len(world.history)
    assert summary.maps == 70 and summary.group_members == 30
    assert summary.unmatched_names >= 8  # former members, kept as rows without a publisher_id
    assert summary.needs_review >= 3


def test_history_problems_stored_and_warned(run):
    import sqlite3

    from core.freshness import read_freshness

    conn = sqlite3.connect(run["coverage"])
    kinds = sorted(r[0] for r in conn.execute("SELECT kind FROM history_problems"))
    conn.close()
    assert kinds == ["backwards", "backwards", "backwards", "duplicate"]  # planted faults; the import still ran
    assert read_freshness(Path(run["coverage"]), 30).history_problems == 3  # red only: the duplicate is yellow


def test_no_name_anywhere_on_the_project_side(run):
    result = scan([run["project"]], run["names"])
    assert result.errors == []
    assert result.clean, [f.describe() for f in result.findings]
    scanned = {p.name for p in run["project"].rglob("*") if p.is_file()}
    assert {"coverage.db", "import.log", "monthly.pdf", "insight-pack.json"} <= scanned


def test_canaries_are_where_they_belong(run):
    """Positive control: the scanner does find them in the inbox and in the identity database."""
    inbox_labels = {f.label for f in scan([run["inbox"]], run["names"]).findings}
    assert run["canary_labels"] <= inbox_labels
    identity_files = [p for p in run["identity_dir"].iterdir() if p.is_file()]
    assert len(identity_files) >= 1
    identity_labels = {f.label for f in scan(identity_files, run["names"]).findings}
    assert run["canary_labels"] <= identity_labels


def test_log_withheld_the_careless_line(run):
    text = (run["project"] / "logs" / "import.log").read_text(encoding="utf-8")
    assert "withheld" in text and "history:" in text


def test_coverage_holds_only_random_ids(run):
    import sqlite3

    conn = sqlite3.connect(run["coverage"])
    ids = [r[0] for r in conn.execute("SELECT publisher_id FROM publishers")]
    conn.close()
    assert ids and all(i.startswith("P") and len(i) == 7 for i in ids)


def test_report_is_deleted_when_the_leak_check_fails(run, tmp_path: Path):
    out = tmp_path / "blocked.pdf"
    with pytest.raises(ReportBlocked):
        build_report(run["coverage"], out, lambda path: False)
    assert not out.exists()
