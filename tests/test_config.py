from datetime import date
from pathlib import Path

import pytest

from core.config import PROJECT_ROOT, ConfigError, check_identity_dir, load_config


def test_example_config_loads():
    cfg = load_config(PROJECT_ROOT / "config.example.toml")
    assert cfg.app_mode == "normal"
    assert cfg.group_reliable_from == date(2025, 12, 7)
    assert cfg.coverage_db == PROJECT_ROOT / "private" / "coverage.db"
    assert cfg.identity_dir == PROJECT_ROOT / "private" / "identity"
    assert cfg.inbox_dir == PROJECT_ROOT / "private" / "inbox"
    assert cfg.demo_db == PROJECT_ROOT / "data" / "demo" / "coverage.db"


def test_identity_dir_inside_project_is_refused_except_private():
    with pytest.raises(ConfigError, match="only under private"):
        check_identity_dir(PROJECT_ROOT / "identity")
    with pytest.raises(ConfigError, match="only under private"):
        check_identity_dir(PROJECT_ROOT / "data" / "identity")
    check_identity_dir(PROJECT_ROOT / "private" / "identity")


def test_private_folder_is_git_ignored():
    lines = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "private/" in lines


def test_identity_dir_in_synced_folder_is_refused(tmp_path: Path):
    with pytest.raises(ConfigError, match="cloud-synced"):
        check_identity_dir(tmp_path / "OneDrive - Personal" / "identity")


def test_identity_dir_outside_project_is_allowed(tmp_path: Path):
    check_identity_dir(tmp_path / "identity")


def test_bad_app_mode_is_refused(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text(f"private_dir = '{tmp_path / 'p'}'\napp_mode = 'live'\ngroup_reliable_from = 2025-12-07\n")
    with pytest.raises(ConfigError, match="app_mode"):
        load_config(cfg)
