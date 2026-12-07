from datetime import date
from pathlib import Path

import pytest

from core.config import PROJECT_ROOT, ConfigError, check_identity_dir, load_config


def test_example_config_loads():
    cfg = load_config(PROJECT_ROOT / "config.example.toml")
    assert cfg.app_mode == "normal"
    assert cfg.group_reliable_from == date(2025, 12, 7)
    assert cfg.coverage_db == PROJECT_ROOT / "data" / "coverage.db"


def test_identity_dir_inside_project_is_refused():
    with pytest.raises(ConfigError, match="outside the project"):
        check_identity_dir(PROJECT_ROOT / "identity")


def test_identity_dir_in_synced_folder_is_refused(tmp_path: Path):
    with pytest.raises(ConfigError, match="cloud-synced"):
        check_identity_dir(tmp_path / "OneDrive - Personal" / "identity")


def test_identity_dir_outside_project_is_allowed(tmp_path: Path):
    check_identity_dir(tmp_path / "identity")


def test_bad_app_mode_is_refused(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text(f"identity_dir = '{tmp_path / 'id'}'\napp_mode = 'live'\ngroup_reliable_from = 2025-12-07\n")
    with pytest.raises(ConfigError, match="app_mode"):
        load_config(cfg)
