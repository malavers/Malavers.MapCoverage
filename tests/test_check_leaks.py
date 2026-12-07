"""check-leaks CLI parts: names from a temporary identity.db, staged-file blocking, the hook. Synthetic names only."""

import subprocess
from pathlib import Path

import pytest

from core.check_leaks import HOOK, blocked_reason, check_staged, load_names, report
from core.identity import open_identity
from core.leakscan import scan


@pytest.fixture
def identity_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "identity"
    with open_identity(folder) as store:
        pid = store.add_person("Zzyzx Testperson")
        store.add_alias("Zed Testperson", pid)
    return folder


def test_names_come_from_identity_with_safe_labels(identity_dir: Path):
    source = load_names(identity_dir)
    assert set(source.names) == {"Zzyzx Testperson", "Zed Testperson"}
    assert len(set(source.names.values())) == 1 and next(iter(source.names.values())).startswith("P")


def test_missing_identity_is_not_created(tmp_path: Path):
    source = load_names(tmp_path / "nowhere")
    assert source.names == {} and "no identity.db" in source.note
    assert not (tmp_path / "nowhere").exists()


def test_demo_mode_does_not_open_identity(identity_dir: Path):
    source = load_names(identity_dir, app_mode="demo")
    assert source.names == {} and "demo mode" in source.note


def test_report_output_never_shows_the_name(identity_dir: Path, tmp_path: Path, capsys):
    (tmp_path / "out.txt").write_text("prepared by zed testperson")
    source = load_names(identity_dir)
    code = report(scan([tmp_path / "out.txt"], source.names), source)
    out = capsys.readouterr().out
    assert code == 1 and "LEAK" in out
    assert "testperson" not in out.lower()


@pytest.mark.parametrize(
    ("path", "blocked"),
    [
        ("data/coverage.db", True),
        ("exports/Map-History.xlsx", True),
        ("notes/list.csv", True),
        ("saved/Groups.html", True),
        ("reports/2026-11.pdf", True),
        ("config.toml", True),
        (".env.local", True),
        ("data/coverage.db-wal", True),
        ("app/templates/base.html", False),
        ("tests/fixtures/inbox/Map-History.xlsx", False),
        ("core/db.py", False),
        ("private/notes.txt", True),
        ("private/identity/identity.db", True),
        ("vault/mapcoverage.vault", False),  # allowed by path; its content is checked in staged mode
        ("vault/mapcoverage.vault.tmp", True),
        ("vault/coverage.db", True),
        ("vault/notes.txt", True),
        ("config.example.toml", False),
    ],
)
def test_blocked_paths(path: str, blocked: bool):
    assert (blocked_reason(path) is not None) == blocked


def test_staged_mode_blocks_files_and_scans_the_index(identity_dir: Path, tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "notes.md").write_text("ask Zzyzx Testperson about C-01")
    (repo / "clean.py").write_text("x = 1\n")
    (repo / "dump.xlsx").write_bytes(b"not really a workbook")
    subprocess.run(["git", "add", "notes.md", "clean.py", "dump.xlsx"], cwd=repo, check=True)
    (repo / "notes.md").write_text("cleaned in the working copy, but the index still has the name")

    blocked, result = check_staged(repo, load_names(identity_dir))
    assert blocked == ["dump.xlsx: blocked (.xlsx files may hold names or real data)"]
    assert [f.path.as_posix() for f in result.findings] == ["notes.md"]


def test_hook_script_uses_lf_and_never_skips():
    assert "\r" not in HOOK and HOOK.startswith("#!/bin/sh")
    assert "--staged" in HOOK and "--no-verify" in HOOK  # mentioned only to say never use it
