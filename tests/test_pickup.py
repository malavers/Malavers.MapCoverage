"""Downloads pick-up, export recognition, Edge profiles and settings. Synthetic files only."""

import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from core import edge
from core.demo.exports import write_all
from core.demo.world import build_world
from core.ingest.detect import detect_kind
from core.pickup import (
    OTHER_SITE,
    READY,
    UNKNOWN_SOURCE,
    delete_found,
    is_synced,
    move_to_inbox,
    older,
    preticked,
    read_source,
    scan,
)
from core.settings import AppSettings, SettingsError, check_url, load_settings, save_settings

HOST = "deckhand.org.au"


def mark(path: Path, host_url: str | None = None, referrer: str | None = None) -> None:
    """Write the Mark of the Web note that Edge and Chrome add to downloads."""
    lines = ["[ZoneTransfer]", "ZoneId=3"]
    if referrer:
        lines.append(f"ReferrerUrl={referrer}")
    if host_url:
        lines.append(f"HostUrl={host_url}")
    try:
        Path(f"{path}:Zone.Identifier").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    except OSError:
        pytest.skip("this file system does not support alternate data streams")


@pytest.fixture
def downloads(tmp_path: Path) -> Path:
    folder = tmp_path / "Downloads"
    files = write_all(build_world(), folder)
    mark(files["history"], f"https://{HOST}/territories/export")
    mark(files["status"], f"blob:https://{HOST}/0b9c2a7e-1111")  # built in the page
    mark(files["schedule"], "about:internet", referrer=f"https://www.{HOST}/schedule")  # generic host, real referrer
    # groups page saved with Ctrl+S: no note at all
    other = folder / "Map-History from elsewhere.xlsx"
    other.write_bytes(files["history"].read_bytes())
    mark(other, "https://example.com/file.xlsx")
    decoy = Workbook()
    decoy.active.title = "Maps"
    decoy.active.append(["Map No.", "Something else"])
    decoy.save(folder / "Maps budget.xlsx")
    mark(folder / "Maps budget.xlsx", f"https://{HOST}/x")
    (folder / "notes.txt").write_text("not an export")
    (folder / "page.html").write_text("<h2>Group 1</h2><ul><li>only one group</li></ul>", encoding="utf-8")
    mark(folder / "page.html", f"https://{HOST}/")
    return folder


def test_detect_recognises_only_real_exports(downloads: Path):
    kinds = {f.name: detect_kind(f) for f in downloads.iterdir() if f.is_file()}
    assert kinds["Map-History.xlsx"] == "history"
    assert kinds["Maps_Export.xlsx"] == "status"
    assert kinds["Weekly_Schedule.xlsx"] == "schedule"
    assert kinds["Groups.html"] == "groups"
    assert kinds["Maps budget.xlsx"] is None and kinds["notes.txt"] is None and kinds["page.html"] is None


def test_source_is_read_from_the_mark_of_the_web(downloads: Path):
    assert read_source(downloads / "Map-History.xlsx")[0] == f"https://{HOST}/territories/export"
    assert read_source(downloads / "Groups.html") == (None, None)


def test_scan_lists_exports_with_their_source(downloads: Path):
    found = {f.name: (f.kind, f.status) for f in scan(downloads, HOST)}
    assert found == {
        "Map-History.xlsx": ("history", READY),
        "Maps_Export.xlsx": ("status", READY),
        "Weekly_Schedule.xlsx": ("schedule", READY),
        "Groups.html": ("groups", UNKNOWN_SOURCE),
        "Map-History from elsewhere.xlsx": ("history", OTHER_SITE),
    }


def test_old_files_and_subfolders_are_ignored(downloads: Path):
    old = time.time() - 40 * 86400
    os.utime(downloads / "Map-History.xlsx", (old, old))
    sub = downloads / "sub"
    sub.mkdir()
    (sub / "Maps_Export.xlsx").write_bytes((downloads / "Maps_Export.xlsx").read_bytes())
    names = {f.name for f in scan(downloads, HOST)}
    assert "Map-History.xlsx" not in names and "sub" not in names


def test_move_takes_only_recognised_files_and_never_another_sites(downloads: Path, tmp_path: Path):
    inbox = tmp_path / "private" / "inbox"
    (downloads / "Groups_files").mkdir()
    (downloads / "Groups_files" / "style.css").write_text("x")
    asked = ["Map-History.xlsx", "Groups.html", "Map-History from elsewhere.xlsx", "notes.txt", "../escape.xlsx"]
    moved = move_to_inbox(downloads, asked, inbox, HOST)
    assert moved == ["Map-History.xlsx", "Groups.html"]
    assert (inbox / "Map-History.xlsx").exists() and (inbox / "Groups_files" / "style.css").exists()
    assert (downloads / "Map-History from elsewhere.xlsx").exists() and (downloads / "notes.txt").exists()


def test_name_clash_in_the_inbox_gets_a_number(downloads: Path, tmp_path: Path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "Maps_Export.xlsx").write_bytes(b"earlier")
    move_to_inbox(downloads, ["Maps_Export.xlsx"], inbox, HOST)
    assert (inbox / "Maps_Export (2).xlsx").exists() and (inbox / "Maps_Export.xlsx").read_bytes() == b"earlier"


def test_synced_folders_are_spotted():
    assert is_synced(Path(r"C:\Users\x\OneDrive\Downloads"))
    assert not is_synced(Path(r"C:\Users\x\Downloads"))


# ---- Edge ---------------------------------------------------------------------------------------------------------


@pytest.fixture
def edge_data(tmp_path: Path) -> Path:
    base = tmp_path / "Edge User Data"
    (base / "Profile 9").mkdir(parents=True)
    (base / "Default").mkdir()
    (base / "Local State").write_text(
        json.dumps({"profile": {"info_cache": {"Default": {"name": "Work"}, "Profile 9": {"name": "Personal"}}}})
    )
    prefs = {"download": {"default_directory": str(tmp_path / "Downloads")}}
    (base / "Profile 9" / "Preferences").write_text(json.dumps(prefs))
    return base


def test_profiles_and_their_download_folder(edge_data: Path, tmp_path: Path):
    assert [(p.folder, p.label) for p in edge.list_profiles(edge_data)] == [
        ("Profile 9", "Personal"),
        ("Default", "Work"),
    ]
    assert edge.profile_download_dir("Profile 9", edge_data) == tmp_path / "Downloads"
    assert edge.profile_download_dir("Default", edge_data) is None  # uses Edge's default


def test_open_in_profile_runs_edge_with_the_profile():
    calls = []
    edge.open_in_profile("https://deckhand.org.au/", "Profile 9", edge=Path("msedge.exe"), launch=calls.append)
    assert calls == [["msedge.exe", "--profile-directory=Profile 9", "--new-window", "https://deckhand.org.au/"]]
    with pytest.raises(edge.EdgeError):
        edge.open_in_profile("file:///C:/x", "Profile 9", edge=Path("msedge.exe"), launch=calls.append)


def test_app_window_opens_in_the_settings_profile():
    calls = []
    edge.open_app_window("http://127.0.0.1:8000/", "Profile 9", edge=Path("msedge.exe"), launch=calls.append)
    edge.open_app_window("http://127.0.0.1:8000/", None, edge=Path("msedge.exe"), launch=calls.append)
    assert calls == [
        ["msedge.exe", "--profile-directory=Profile 9", "--new-window", "http://127.0.0.1:8000/"],
        ["msedge.exe", "--new-window", "http://127.0.0.1:8000/"],
    ]
    with pytest.raises(edge.EdgeError):
        edge.open_app_window("https://example.com/", "Profile 9", edge=Path("msedge.exe"), launch=calls.append)


# ---- settings -----------------------------------------------------------------------------------------------------


def test_settings_round_trip_and_host(tmp_path: Path):
    assert load_settings(tmp_path) == AppSettings()
    save_settings(tmp_path, AppSettings("Profile 9", "https://new.deckhand.example.org/app", None))
    loaded = load_settings(tmp_path)
    assert loaded.edge_profile == "Profile 9" and loaded.deckhand_host == "new.deckhand.example.org"


@pytest.mark.parametrize("bad", ["http://deckhand.org.au/", "deckhand.org.au", "https://localhost/", "javascript:x"])
def test_only_https_site_addresses_are_accepted(bad: str):
    with pytest.raises(SettingsError):
        check_url(bad)


def test_scan_handles_missing_folder(tmp_path: Path):
    assert scan(tmp_path / "nope", HOST, now=datetime.now()) == []


# ---- side by side -------------------------------------------------------------------------------------------------


def test_halves_and_invisible_frame():
    from core.window_layout import Rect, halves, is_edge_title, with_frame

    work = Rect(0, 0, 1920, 1040)  # taskbar excluded
    app, deck = halves(work, "left")
    assert (app, deck) == (Rect(0, 0, 960, 1040), Rect(960, 0, 1920, 1040))
    assert halves(work, "right") == (deck, app)
    # Windows 11 windows have a 7 px invisible border left, right and bottom
    window, visible = Rect(100, 100, 914, 700), Rect(107, 100, 907, 693)
    assert with_frame(app, window, visible) == Rect(-7, 0, 967, 1047)
    assert is_edge_title("Log in | Deckhand - Personal - Microsoft​ Edge")
    assert not is_edge_title("app.py - Malavers.MapCoverage - Visual Studio Code")


def test_settings_keep_side_by_side_choices(tmp_path):
    save_settings(tmp_path, AppSettings("Profile 9", side_by_side=False, app_side="right"))
    loaded = load_settings(tmp_path)
    assert loaded.side_by_side is False and loaded.app_side == "right"


def test_only_the_newest_of_each_kind_is_ticked(downloads: Path):
    newer = downloads / "Map-History (2).xlsx"
    newer.write_bytes((downloads / "Map-History.xlsx").read_bytes())
    mark(newer, f"https://{HOST}/territories/export")
    later = time.time() + 60
    os.utime(newer, (later, later))
    found = scan(downloads, HOST)
    assert preticked(found) == {"Map-History (2).xlsx", "Maps_Export.xlsx", "Weekly_Schedule.xlsx"}
    assert "Map-History.xlsx" in older(found) and "Weekly_Schedule.xlsx" not in older(found)


def test_delete_sends_only_recognised_files_to_the_bin(downloads: Path):
    (downloads / "Groups_files").mkdir()
    binned: list[Path] = []
    asked = ["Map-History.xlsx", "Groups.html", "Map-History from elsewhere.xlsx", "notes.txt", "../escape.xlsx"]
    done = delete_found(downloads, asked, HOST, recycle=binned.extend)
    assert done == ["Map-History.xlsx", "Groups.html"]
    assert [p.name for p in binned] == ["Map-History.xlsx", "Groups.html", "Groups_files"]
