"""Load config.toml (falls back to config.example.toml) and check the identity folder rules (brief 2a)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SYNCED_FOLDER_MARKERS = ("onedrive", "dropbox", "icloud", "google drive", "googledrive")


class ConfigError(ValueError):
    """Config is missing a value or breaks a rule."""


@dataclass(frozen=True)
class Config:
    identity_dir: Path
    data_dir: Path
    app_mode: str
    group_reliable_from: date
    freshness_limit_days: int
    report: dict
    thresholds: dict
    source: Path

    @property
    def coverage_db(self) -> Path:
        return self.data_dir / "coverage.db"

    @property
    def demo_db(self) -> Path:
        return self.data_dir / "demo" / "coverage.db"

    @property
    def active_db(self) -> Path:
        """The coverage.db the app shows: the demo file in demo mode."""
        return self.demo_db if self.is_demo else self.coverage_db

    @property
    def is_demo(self) -> bool:
        return self.app_mode == "demo"


def check_identity_dir(identity_dir: Path, project_root: Path = PROJECT_ROOT) -> None:
    """Refuse an identity folder inside the project or inside a cloud-synced folder."""
    resolved = identity_dir.resolve()
    root = project_root.resolve()
    if resolved == root or root in resolved.parents:
        raise ConfigError("identity_dir must be outside the project folder (brief 2a).")
    lowered = str(resolved).lower()
    if any(marker in lowered for marker in SYNCED_FOLDER_MARKERS):
        raise ConfigError("identity_dir must not be in a cloud-synced folder (brief 2a).")


def load_config(path: Path | None = None, project_root: Path = PROJECT_ROOT) -> Config:
    if path is None:
        path = project_root / "config.toml"
        if not path.exists():
            path = project_root / "config.example.toml"
    with path.open("rb") as fh:
        raw = tomllib.load(fh)

    try:
        identity_dir = Path(raw["identity_dir"])
        data_dir = Path(raw.get("data_dir", "data"))
        app_mode = os.environ.get("APP_MODE") or raw.get("app_mode", "normal")  # APP_MODE=demo wins
        group_reliable_from = raw["group_reliable_from"]
    except KeyError as exc:
        raise ConfigError(f"config is missing {exc.args[0]}") from None

    if app_mode not in ("normal", "demo"):
        raise ConfigError("app_mode must be 'normal' or 'demo'.")
    if not isinstance(group_reliable_from, date):
        raise ConfigError("group_reliable_from must be a date, e.g. 2025-12-07 (no quotes).")
    if not data_dir.is_absolute():
        data_dir = project_root / data_dir
    check_identity_dir(identity_dir, project_root)

    return Config(
        identity_dir=identity_dir,
        data_dir=data_dir,
        app_mode=app_mode,
        group_reliable_from=group_reliable_from,
        freshness_limit_days=int(raw.get("freshness_limit_days", 14)),
        report=raw.get("report", {}),
        thresholds=raw.get("thresholds", {}),
        source=path,
    )
