"""Microsoft Edge on this laptop: its profiles, each profile's download folder, and opening a page in a profile.

Used so the app can open Deckhand in the chosen profile and find where that profile saves downloads. Reads only
Edge's own settings files ("Local State" and a profile's "Preferences"); never cookies, history or passwords.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

USER_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Microsoft" / "Edge" / "User Data"
EDGE_CANDIDATES = [
    Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
]


class EdgeError(RuntimeError):
    pass


@dataclass(frozen=True)
class Profile:
    folder: str  # e.g. "Profile 9": what Edge needs
    label: str  # the name shown in Edge's profile menu


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}


def list_profiles(user_data: Path = USER_DATA) -> list[Profile]:
    cache = _read_json(user_data / "Local State").get("profile", {}).get("info_cache", {})
    profiles = [Profile(folder, str(info.get("name") or folder)) for folder, info in cache.items()]
    return sorted(profiles, key=lambda p: p.label.lower())


def profile_download_dir(folder: str, user_data: Path = USER_DATA) -> Path | None:
    """The folder this profile saves downloads to, or None when it uses Edge's default."""
    value = _read_json(user_data / folder / "Preferences").get("download", {}).get("default_directory")
    return Path(value) if value else None


def find_edge() -> Path:
    for candidate in EDGE_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise EdgeError("Microsoft Edge was not found.")


def open_in_profile(url: str, folder: str, *, edge: Path | None = None, launch=subprocess.Popen) -> None:
    """Open url in a new Edge window using the given profile folder. Only https addresses are opened."""
    if not url.startswith("https://"):
        raise EdgeError("only https:// addresses are opened.")
    launch([str(edge or find_edge()), f"--profile-directory={folder}", "--new-window", url])  # noqa: S603 - fixed program, checked url


def open_app_window(url: str, folder: str | None, *, edge: Path | None = None, launch=subprocess.Popen) -> None:
    """Open the app (this laptop only) in a new Edge window, in the profile chosen in Settings.

    With no profile chosen yet, Edge uses the profile it last used; Settings asks for one.
    """
    if not url.startswith("http://127.0.0.1:"):
        raise EdgeError("only this laptop's app address is opened.")
    profile = [f"--profile-directory={folder}"] if folder else []
    launch([str(edge or find_edge()), *profile, "--new-window", url])  # noqa: S603 - fixed program, checked url
