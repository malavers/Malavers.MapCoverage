"""The bare app: starts, shows 'data as of', demo mode, phone-width page. No names involved."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app, nice_date
from core.config import PROJECT_ROOT, load_config
from core.db import open_coverage
from core.demo.make_demo import make_demo
from core.freshness import read_freshness


@pytest.fixture
def cfg(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    base = load_config(PROJECT_ROOT / "config.example.toml")
    return replace(base, private_dir=tmp_path / "private", demo_dir=tmp_path / "demo")


def test_home_with_no_data(cfg):
    page = TestClient(create_app(cfg)).get("/")
    assert page.status_code == 200
    assert "No data loaded yet" in page.text
    assert 'name="viewport"' in page.text
    assert not cfg.coverage_db.exists()  # viewing never creates the database


def test_home_in_demo_mode(cfg):
    demo_cfg = replace(cfg, app_mode="demo")
    make_demo(demo_cfg.demo_db)
    page = TestClient(create_app(demo_cfg)).get("/")
    assert "Demo data" in page.text and "Synthetic demo data, as of 5 Dec 2026" in page.text
    assert "Data as of 5 Dec 2026" in page.text


def test_home_shows_each_source_and_stale_warning(cfg):
    conn = open_coverage(cfg.coverage_db)
    with conn:
        for source, as_of in [("history", "2026-12-01"), ("status", "2026-12-01"), ("groups", "2026-10-01")]:
            conn.execute(
                "INSERT INTO data_loads (source_type, data_as_of, loaded_at) VALUES (?, ?, '2026-12-01T09:00:00')",
                (source, as_of),
            )
    conn.close()
    fresh = read_freshness(cfg.coverage_db, 14, today=date(2026, 12, 5))
    assert fresh.overall == date(2026, 10, 1) and fresh.any_stale
    assert [s.stale for s in fresh.sources] == [False, False, True, True]  # schedule never loaded
    page = TestClient(create_app(cfg)).get("/")
    assert "Map history" in page.text and "Not loaded" in page.text
    assert "Data as of 1 Oct 2026" in page.text


def test_app_mode_env_overrides_config(monkeypatch):
    monkeypatch.setenv("APP_MODE", "demo")
    assert load_config(PROJECT_ROOT / "config.example.toml").is_demo


def test_health(cfg):
    assert TestClient(create_app(cfg)).get("/health").json() == {"ok": True, "mode": "normal"}


def test_nice_date():
    assert nice_date(date(2026, 3, 7)) == "7 Mar 2026"
