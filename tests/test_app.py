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
    return replace(
        base, private_dir=tmp_path / "private", demo_dir=tmp_path / "demo", vault_file=tmp_path / "vault" / "v.vault"
    )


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


# ---- vault screens (synthetic bytes only; the passphrase never comes back in a page) --------------------------------

PASS = "correct horse battery staple"


def make_db(path: Path, marker: str) -> bytes:
    """A real, empty coverage.db with a marker table (the home page reads it), returned as bytes for comparing."""
    conn = open_coverage(path)
    conn.execute("CREATE TABLE marker (x TEXT)")
    conn.execute("INSERT INTO marker VALUES (?)", (marker,))
    conn.commit()
    conn.close()
    return path.read_bytes()


def test_vault_first_save_then_open_on_another_laptop(cfg, tmp_path):
    data = make_db(cfg.coverage_db, "synthetic coverage")
    client = TestClient(create_app(cfg))
    assert "This laptop has changes not in the vault" in client.get("/").text

    page = client.post("/vault/save", data={"passphrase": PASS, "passphrase_again": "typo " + PASS})
    assert page.status_code == 400 and "differ" in page.text and not cfg.vault_file.exists()

    page = client.post("/vault/save", data={"passphrase": PASS, "passphrase_again": PASS})
    assert page.status_code == 200 and "not in a git repository" in page.text  # saved; tmp folder is not a repo
    assert PASS not in page.text and cfg.vault_file.exists()
    assert "in step" in client.get("/vault").text

    other = replace(cfg, private_dir=tmp_path / "other")
    client_b = TestClient(create_app(other))
    assert "The vault is newer than this laptop" in client_b.get("/").text
    assert client_b.post("/vault/open", data={"passphrase": "wrong one"}).status_code == 400
    page = client_b.post("/vault/open", data={"passphrase": PASS})
    assert "Opened" in page.text and other.coverage_db.read_bytes() == data


def test_vault_conflict_needs_the_tick_box(cfg, tmp_path):
    a = make_db(cfg.coverage_db, "laptop A")
    TestClient(create_app(cfg)).post("/vault/save", data={"passphrase": PASS, "passphrase_again": PASS})
    other = replace(cfg, private_dir=tmp_path / "other")
    b = make_db(other.coverage_db, "laptop B, never in step")
    client_b = TestClient(create_app(other))
    assert "both changed" in client_b.get("/").text

    assert client_b.post("/vault/open", data={"passphrase": PASS}).status_code == 400
    assert other.coverage_db.read_bytes() == b
    client_b.post("/vault/open", data={"passphrase": PASS, "replace_anyway": "true"})
    assert other.coverage_db.read_bytes() == a
    assert (other.private_dir / "previous" / "coverage.db").read_bytes() == b


def test_demo_mode_has_no_vault(cfg):
    page = TestClient(create_app(replace(cfg, app_mode="demo"))).get("/vault")
    assert "Demo mode does not use the vault" in page.text


def test_vault_form_can_be_filled_by_bitwarden(cfg):
    make_db(cfg.coverage_db, "synthetic coverage")
    client = TestClient(create_app(cfg))
    first = client.get("/vault").text
    assert 'autocomplete="username" value="Map Coverage vault"' in first
    assert first.count('autocomplete="new-password"') == 2  # first save: Bitwarden can offer to save it
    page = client.post(
        "/vault/save", data={"username": "Map Coverage vault", "passphrase": PASS, "passphrase_again": PASS}
    )
    assert PASS not in page.text
    assert cfg.vault_file.exists()

    conn = open_coverage(cfg.coverage_db)  # a change on this laptop, so the form shows again
    conn.execute("INSERT INTO marker VALUES ('more work')")
    conn.commit()
    conn.close()
    later = client.get("/vault").text
    assert 'autocomplete="current-password"' in later and 'name="passphrase_again"' not in later


# ---- import screen (synthetic exports only) ------------------------------------------------------------------------


def test_import_screen_lists_and_checks_the_inbox(cfg, monkeypatch):
    from core.demo.exports import write_all
    from core.demo.world import CANARY_NAMES, build_world

    opened = []
    monkeypatch.setattr("app.main.open_folder", opened.append)
    client = TestClient(create_app(cfg))
    empty = client.get("/import").text
    assert "Nothing to review yet" in empty and 'class="stage-bar"' in empty and 'href="#stage-3"' in empty
    assert "Nothing in the inbox to check" in client.post("/import/check").text  # a message, not a crash
    assert "Nothing in the inbox to preview" in client.post("/import/preview").text

    client.post("/import/open-folder")
    assert opened == [cfg.inbox_dir] and cfg.inbox_dir.is_dir()  # created if missing

    write_all(build_world(), cfg.inbox_dir)
    page = client.get("/import").text
    assert "Maps_Export.xlsx" in page and ">Preview inbox<" in page and "Check files only" in page
    names = [f.name for f in cfg.inbox_dir.iterdir()]
    page = client.post("/import/check", data={"use": names}).text
    assert "looks like: history" in page and "Name-A" in page and 'id="copy"' in page
    assert (
        "3 red: not used" in page and "1 yellow: used" in page and "Check-in is before check-out" in page
    )  # planted faults
    for name in CANARY_NAMES:
        assert name not in page


def test_import_screen_in_demo_mode(cfg):
    page = TestClient(create_app(replace(cfg, app_mode="demo"))).post("/import/check")
    assert "Demo mode does not read the inbox" in page.text


# ---- settings, Open Deckhand, Downloads pick-up (fake Edge data, synthetic exports) --------------------------------


@pytest.fixture
def edge_setup(tmp_path):
    import json

    base = tmp_path / "edge"
    (base / "Profile 9").mkdir(parents=True)
    (base / "Local State").write_text(json.dumps({"profile": {"info_cache": {"Profile 9": {"name": "Personal"}}}}))
    downloads = tmp_path / "dl"
    downloads.mkdir()
    (base / "Profile 9" / "Preferences").write_text(json.dumps({"download": {"default_directory": str(downloads)}}))
    return base, downloads


def test_settings_choose_profile_then_open_deckhand(cfg, edge_setup, monkeypatch):
    base, downloads = edge_setup
    opened = []
    monkeypatch.setattr("app.main.open_deckhand", lambda url, profile: opened.append((url, profile)))
    arranged = []
    monkeypatch.setattr("app.main.arrange_windows", arranged.append)
    client = TestClient(create_app(cfg, edge_user_data=base))

    page = client.get("/settings").text
    assert "Personal (Profile 9)" in page and "Choose the Edge profile in Settings first" in page
    assert client.post("/deckhand/open", data={"back": "/import"}, follow_redirects=False).headers["location"] == (
        "/settings"
    )  # no profile yet

    assert (
        client.post(
            "/settings", data={"edge_profile": "Profile 99", "deckhand_url": "https://deckhand.org.au/"}
        ).status_code
        == 400
    )
    assert (
        client.post("/settings", data={"edge_profile": "Profile 9", "deckhand_url": "http://x.org/"}).status_code == 400
    )
    page = client.post("/settings", data={"edge_profile": "Profile 9", "deckhand_url": "https://deckhand.org.au/"})
    assert "Saved." in page.text and str(downloads) in page.text and "the Edge profile" in page.text

    reply = client.post("/deckhand/open", data={"back": "/vault"}, follow_redirects=False)
    assert reply.headers["location"] == "/vault" and opened == [("https://deckhand.org.au/", "Profile 9")]
    assert arranged == []  # the tick box was not sent with the form above, so side by side is off
    reply = client.post("/deckhand/open", data={"back": "https://evil.example/"}, follow_redirects=False)
    assert reply.headers["location"] == "/import"  # only paths inside the app
    for after_form, page in [("/import/check", "/import"), ("/vault/save", "/vault"), ("/", "/")]:
        reply = client.post("/deckhand/open", data={"back": after_form}, follow_redirects=False)
        assert reply.headers["location"] == page  # never a form-only address (405 page, no window title)


def test_import_picks_up_from_the_profile_downloads(cfg, edge_setup, monkeypatch):
    from pathlib import Path as P

    from core.demo.exports import write_all
    from core.demo.world import build_world

    base, downloads = edge_setup
    files = write_all(build_world(), downloads)
    for kind in ("history", "status"):
        P(f"{files[kind]}:Zone.Identifier").write_text(
            "[ZoneTransfer]\r\nZoneId=3\r\nHostUrl=https://deckhand.org.au/x\r\n"
        )
    client = TestClient(create_app(cfg, edge_user_data=base))
    client.post("/settings", data={"edge_profile": "Profile 9", "deckhand_url": "https://deckhand.org.au/"})

    page = client.get("/import").text
    assert "Map-History.xlsx" in page and "Source unknown: tick to move" in page  # schedule and groups have no note
    binned: list = []
    monkeypatch.setattr("core.pickup._recycle", binned.extend)
    page = client.post("/import/pickup", data={"names": ["Map-History.xlsx", "Maps_Export.xlsx"]}).text
    assert "Finish move and preview" in page and "Send the other 2 Deckhand exports" in page  # asks first
    assert not (cfg.inbox_dir / "Map-History.xlsx").exists()
    rest = ["Weekly_Schedule.xlsx", "Groups.html"]
    page = client.post(
        "/import/pickup/confirm", data={"names": ["Map-History.xlsx", "Maps_Export.xlsx"], "binned": rest}
    ).text
    assert "Moved 2 files to the inbox. Sent 2 others to the Recycle Bin. Preview below." in page
    assert 'id="import-btn"' in page and "2.1 What will change" in page  # the preview ran by itself
    assert (cfg.inbox_dir / "Map-History.xlsx").exists() and not files["history"].exists()
    assert sorted(b.name for b in binned) == sorted(rest)
    assert client.post("/import/pickup", data={}).status_code == 200


def test_move_clash_replaces_or_keeps_both(cfg, edge_setup, monkeypatch):
    import os

    from core.demo.exports import write_status
    from core.demo.world import build_world

    base, downloads = edge_setup
    client = TestClient(create_app(cfg, edge_user_data=base))
    client.post("/settings", data={"edge_profile": "Profile 9", "deckhand_url": "https://deckhand.org.au/"})
    monkeypatch.setattr("core.pickup._recycle", lambda paths: None)
    cfg.inbox_dir.mkdir(parents=True)
    old = write_status(build_world(), cfg.inbox_dir)
    os.utime(old, (1e9, 1e9))
    write_status(build_world(), downloads)
    page = client.post("/import/pickup", data={"names": ["Maps_Export.xlsx"]}).text
    assert "is already in the inbox" in page and 'name="replace" value="Maps_Export.xlsx" checked' in page
    client.post("/import/pickup/confirm", data={"names": ["Maps_Export.xlsx"], "replace": ["Maps_Export.xlsx"]})
    assert [f.name for f in cfg.inbox_dir.iterdir()] == ["Maps_Export.xlsx"] and old.stat().st_mtime > 1e9

    write_status(build_world(), downloads)
    client.post("/import/pickup/confirm", data={"names": ["Maps_Export.xlsx"]})  # replace unticked: keep both
    assert sorted(f.name for f in cfg.inbox_dir.iterdir()) == ["Maps_Export (2).xlsx", "Maps_Export.xlsx"]


def test_side_by_side_setting_arranges_windows(cfg, edge_setup, monkeypatch):
    base, _ = edge_setup
    arranged = []
    monkeypatch.setattr("app.main.open_deckhand", lambda url, profile: None)
    monkeypatch.setattr("app.main.arrange_windows", arranged.append)
    client = TestClient(create_app(cfg, edge_user_data=base))
    page = client.post(
        "/settings",
        data={
            "edge_profile": "Profile 9",
            "deckhand_url": "https://deckhand.org.au/",
            "side_by_side": "true",
            "app_side": "right",
        },
    ).text
    assert 'value="right" checked' in page
    client.post("/deckhand/open", data={"back": "/import"})
    assert arranged == ["right"]


def test_import_preview_then_apply_deletes_the_files(cfg, monkeypatch):
    import re

    from core.demo.exports import write_all
    from core.demo.world import build_world

    write_all(build_world(), cfg.inbox_dir)
    (cfg.inbox_dir / "notes.txt").write_text("not an export")
    binned: list = []
    monkeypatch.setattr("core.pickup._recycle", binned.extend)
    use = [f.name for f in cfg.inbox_dir.iterdir() if f.suffix != ".txt"]
    client = TestClient(create_app(cfg))
    assert re.search(r"notes.txt</td>.*?ignored", client.get("/import").text, re.S)  # listed, not used
    page = client.post("/import/preview", data={"use": use})
    assert page.status_code == 200
    assert "Map history" in page.text and "Saturday groups" in page.text and "30 joined" in page.text
    assert "1 pending (out in the status but not yet in the history" in page.text
    assert all(s.data_as_of is None for s in read_freshness(cfg.coverage_db, 30).sources)  # preview wrote nothing
    fingerprint = re.search(r'name="fingerprint" value="([0-9a-f]+)"', page.text).group(1)

    stale = client.post("/import/apply", data={"fingerprint": "different", "use": use})
    assert "files changed since the preview" in stale.text
    assert len(list(cfg.inbox_dir.iterdir())) == 5

    undecided = client.post("/import/apply", data={"fingerprint": fingerprint, "use": use}).text
    assert "Not imported yet. Still to decide: Yellow (2.2)" in undecided and "Red (2.3)" in undecided
    decided = {"fingerprint": fingerprint, "use": use, "y_mode": "all", "r_mode": "all"}
    done = client.post("/import/apply", data=decided)
    assert "Imported." in done.text and "Deleted from the inbox" in done.text
    assert "Also sent to the Recycle Bin (not used): notes.txt" in done.text
    assert (
        "The data changed: save it" in done.text
        and 'href="/vault"' in done.text
        and "Copy summary for Claude" in done.text
    )
    assert "import applied:" in done.text and "unmatched history names" in done.text
    assert [b.name for b in binned] == ["notes.txt"]  # the unused file; the imported ones were deleted


def test_names_to_match_after_an_import(cfg, monkeypatch):
    import re

    from core.demo.exports import write_all
    from core.demo.world import build_world

    write_all(build_world(), cfg.inbox_dir)
    monkeypatch.setattr("core.pickup._recycle", lambda paths: None)
    use = [f.name for f in cfg.inbox_dir.iterdir()]
    client = TestClient(create_app(cfg))
    page = client.post("/import/preview", data={"use": use})
    fingerprint = re.search(r'name="fingerprint" value="([0-9a-f]+)"', page.text).group(1)
    undecided = client.post("/import/apply", data={"fingerprint": fingerprint, "use": use}).text
    assert "Not imported yet. Still to decide: Yellow (2.2)" in undecided and "Red (2.3)" in undecided
    decided = {"fingerprint": fingerprint, "use": use, "y_mode": "all", "r_mode": "all"}
    done = client.post("/import/apply", data=decided)
    assert 'id="names"' in done.text and "2.4 Names to match" in done.text and "Save choices" in done.text
    keys = re.findall(r'name="choice_(\d+)"', done.text)
    assert len(keys) >= 8 and "Role: CO" in done.text and "Moved (no longer" in done.text and "Hide names" in done.text

    nothing = client.post("/import/names", data={})
    assert "Nothing saved" in nothing.text
    saved = client.post("/import/names", data={f"choice_{keys[0]}": "role:co", f"choice_{keys[1]}": "moved"})
    assert "Saved 2 choices" in saved.text
    assert len(re.findall(r'name="choice_(\d+)"', saved.text)) == len(keys) - 2


def test_names_to_match_in_demo_mode(cfg):
    demo_cfg = replace(cfg, app_mode="demo")
    make_demo(demo_cfg.demo_db)
    client = TestClient(create_app(demo_cfg))
    assert "Names to match" not in client.get("/import").text
    assert "Demo mode has no names" in client.post("/import/names", data={}).text


def test_review_decides_each_card_and_remembers(cfg, monkeypatch):
    import re

    from core.demo.exports import write_all
    from core.demo.world import build_world

    monkeypatch.setattr("core.pickup._recycle", lambda paths: None)
    client = TestClient(create_app(cfg))

    def preview():
        write_all(build_world(), cfg.inbox_dir)
        page = client.post("/import/preview", data={}).text  # no files named: the newest of each kind
        fingerprint = re.search(r'name="fingerprint" value="([0-9a-f]+)"', page).group(1)
        use = sorted(set(re.findall(r'name="use" value="([^"]+)"', page)))
        return page, {"fingerprint": fingerprint, "use": use}

    page, form = preview()
    assert "2.2 Yellow" in page and "2.3 Red" in page and "Accept all assumptions" in page
    ticks = re.findall(r'name="tick_(\d+)" value="1" class="r-tick"', page)
    part = client.post("/import/apply", data={**form, "y_mode": "all", "r_mode": "select", f"tick_{ticks[0]}": "1"})
    assert "exclude every red row" in part.text  # one red row left unticked: not imported
    done = client.post("/import/apply", data={**form, "y_mode": "all", "r_mode": "all"}).text
    assert "Imported." in done

    page, form = preview()  # the same rows again: remembered, collapsed, nothing new to decide
    assert "1 decided earlier" in page and "3 excluded earlier" in page and 'type="radio" name="y_mode"' not in page
    assert "2.4 Names to match" in page and "Not sure yet" in page
    keys = re.findall(r'name="choice_(\d+)"', page)
    names = {f"choice_{k}": "" for k in keys}
    assert "Names (2.4)" in client.post("/import/apply", data={**form, **names}).text  # a name on Choose…
    names = {f"choice_{k}": "unsure" for k in keys} | {f"choice_{keys[0]}": "moved"}
    done = client.post("/import/apply", data={**form, **names}).text
    assert "Imported." in done
    assert len(re.findall(r'name="choice_(\d+)"', done)) == len(keys) - 1  # Not sure yet: asked again
