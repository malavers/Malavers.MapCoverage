"""Close in the top bar: one click closes the Deckhand and app windows and stops the app; warns about vault changes."""

import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.main import create_app
from core.config import PROJECT_ROOT, load_config
from core.db import open_coverage
from core.window_layout import windows_to_close


@pytest.fixture
def cfg(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    base = load_config(PROJECT_ROOT / "config.example.toml")
    return replace(
        base, private_dir=tmp_path / "private", demo_dir=tmp_path / "demo", vault_file=tmp_path / "vault" / "v.vault"
    )


@pytest.fixture
def shut_downs(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "shut_down_later", lambda app, delay=1.0: calls.append(app))
    return calls


def test_close_button_on_every_page(cfg):
    page = TestClient(create_app(cfg)).get("/")
    assert 'action="/close"' in page.text


def test_close_with_nothing_to_save_closes_straight_away(cfg, shut_downs):
    page = TestClient(create_app(cfg)).post("/close")
    assert page.status_code == 200 and "Closing" in page.text
    assert len(shut_downs) == 1


def test_close_with_unsaved_changes_asks_first(cfg, shut_downs):
    open_coverage(cfg.coverage_db).close()  # data on this laptop, no vault yet: changes to save
    client = TestClient(create_app(cfg))
    page = client.post("/close")
    assert "Close Map Coverage?" in page.text and "/vault?then=close" in page.text and "Close anyway" in page.text
    assert shut_downs == []
    page = client.post("/close", data={"anyway": "true"})
    assert "Closing" in page.text and len(shut_downs) == 1


def test_vault_page_offers_save_then_close(cfg):
    open_coverage(cfg.coverage_db).close()
    page = TestClient(create_app(cfg)).get("/vault?then=close")
    assert 'name="then_close"' in page.text and "Save to vault, then close" in page.text


def test_shut_down_stops_the_app_when_launched_by_shortcut(monkeypatch):
    closed, stopped = [], []
    monkeypatch.setattr(main, "close_windows", lambda: closed.append(True))
    app = create_app(replace(load_config(PROJECT_ROOT / "config.example.toml"), app_mode="demo"))
    app.state.stop = lambda: stopped.append(True)
    main.shut_down_later(app, delay=0)
    for _ in range(50):
        if stopped:
            break
        time.sleep(0.05)
    assert closed and stopped


def test_only_app_and_deckhand_windows_are_closed():
    windows = [
        (1, "Home · Map Coverage - Microsoft Edge"),
        (2, "Maps - Deckhand - Microsoft Edge"),
        (3, "Inbox - Outlook - Microsoft Edge"),
        (4, "Malavers.MapCoverage - GitHub - Microsoft Edge"),
    ]
    assert windows_to_close(windows) == [1, 2]
