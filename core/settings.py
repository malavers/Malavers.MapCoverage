"""Per-laptop app settings chosen on the Settings screen: Edge profile, Deckhand address, downloads folder.

Saved as `app-settings.json` in the private folder: it differs per laptop (profile folders differ), is git-ignored
and does not travel in the vault. config.toml stays for settings that are the same everywhere.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from urllib.parse import urlparse

SETTINGS_FILE = "app-settings.json"
DEFAULT_DECKHAND_URL = "https://deckhand.org.au/"


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class AppSettings:
    edge_profile: str | None = None  # Edge profile folder, e.g. "Profile 9"
    deckhand_url: str = DEFAULT_DECKHAND_URL
    downloads_dir: str | None = None  # override; None means "the Edge profile's download folder"
    side_by_side: bool = True  # arrange the app and Deckhand windows when opening Deckhand
    app_side: str = "left"  # which half the app takes

    @property
    def deckhand_host(self) -> str:
        """The site exports must come from to be picked up."""
        return (urlparse(self.deckhand_url).hostname or "").lower()


def check_url(url: str) -> str:
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or "." not in parsed.hostname:
        raise SettingsError(
            "the Deckhand address must start with https:// and name a site, e.g. https://deckhand.org.au/"
        )
    return url


def load_settings(private_dir: Path) -> AppSettings:
    path = private_dir / SETTINGS_FILE
    if not path.is_file():
        return AppSettings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return AppSettings()
    known = {
        k: raw[k] for k in ("edge_profile", "deckhand_url", "downloads_dir", "side_by_side", "app_side") if k in raw
    }
    if known.get("app_side") not in (None, "left", "right"):
        known.pop("app_side")
    return replace(AppSettings(), **known)


def save_settings(private_dir: Path, settings: AppSettings) -> None:
    check_url(settings.deckhand_url)
    private_dir.mkdir(parents=True, exist_ok=True)
    (private_dir / SETTINGS_FILE).write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
