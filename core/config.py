"""Load config.toml (falls back to config.example.toml) and check the private folder rules (brief 2a).

All real data lives in one private folder, by default `private/` inside the repo (git-ignored, blocked by the
pre-commit hook, denied to Claude Code): `inbox/` for raw exports (deleted after import), `identity/identity.db`
(names), `coverage.db` (no names). It travels between laptops only inside the encrypted vault file.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SYNCED_FOLDER_MARKERS = ("onedrive", "dropbox", "icloud", "google drive", "googledrive")
PRIVATE_DIR_NAME = "private"  # the one folder inside the project allowed to hold real data


class ConfigError(ValueError):
    """Config is missing a value or breaks a rule."""


@dataclass(frozen=True)
class Config:
    private_dir: Path
    demo_dir: Path
    vault_file: Path
    app_mode: str
    group_reliable_from: date
    freshness_limit_days: int
    report: dict
    thresholds: dict
    source: Path

    @property
    def identity_dir(self) -> Path:
        return self.private_dir / "identity"

    @property
    def inbox_dir(self) -> Path:
        """Drop new raw exports here. They are deleted once imported."""
        return self.private_dir / "inbox"

    @property
    def data_dir(self) -> Path:
        return self.private_dir

    @property
    def coverage_db(self) -> Path:
        return self.private_dir / "coverage.db"

    @property
    def demo_db(self) -> Path:
        return self.demo_dir / "coverage.db"

    @property
    def active_db(self) -> Path:
        """The coverage.db the app shows: the demo file in demo mode."""
        return self.demo_db if self.is_demo else self.coverage_db

    @property
    def is_demo(self) -> bool:
        return self.app_mode == "demo"


def check_identity_dir(identity_dir: Path, project_root: Path = PROJECT_ROOT) -> None:
    """Refuse an identity folder in a cloud-synced folder, or inside the project anywhere but its private folder."""
    resolved = identity_dir.resolve()
    root = project_root.resolve()
    private = root / PRIVATE_DIR_NAME
    inside_project = resolved == root or root in resolved.parents
    inside_private = resolved == private or private in resolved.parents
    if inside_project and not inside_private:
        raise ConfigError(f"identity data may sit inside the project only under {PRIVATE_DIR_NAME}/ (brief 2a).")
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
        private_dir = Path(raw.get("private_dir", PRIVATE_DIR_NAME))
        demo_dir = Path(raw.get("demo_dir", "data/demo"))
        vault_file = Path(raw.get("vault_file", "vault/mapcoverage.vault"))
        app_mode = os.environ.get("APP_MODE") or raw.get("app_mode", "normal")  # APP_MODE=demo wins
        group_reliable_from = raw["group_reliable_from"]
    except KeyError as exc:
        raise ConfigError(f"config is missing {exc.args[0]}") from None

    if app_mode not in ("normal", "demo"):
        raise ConfigError("app_mode must be 'normal' or 'demo'.")
    if not isinstance(group_reliable_from, date):
        raise ConfigError("group_reliable_from must be a date, e.g. 2025-12-07 (no quotes).")
    if not private_dir.is_absolute():
        private_dir = project_root / private_dir
    if not demo_dir.is_absolute():
        demo_dir = project_root / demo_dir
    if not vault_file.is_absolute():
        vault_file = project_root / vault_file
    check_identity_dir(private_dir / "identity", project_root)

    return Config(
        private_dir=private_dir,
        demo_dir=demo_dir,
        vault_file=vault_file,
        app_mode=app_mode,
        group_reliable_from=group_reliable_from,
        freshness_limit_days=int(raw.get("freshness_limit_days", 14)),
        report=raw.get("report", {}),
        thresholds=raw.get("thresholds", {}),
        source=path,
    )
