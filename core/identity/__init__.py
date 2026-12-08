"""The ONLY code allowed to open identity.db (brief 2a).

Names come in from the parsers and leave as opaque publisher_id values. Nothing outside the allow-list in
pyproject.toml ([tool.ruff.lint.per-file-ignores], rule TID251) may import this package; tests/test_boundary.py
enforces the same list. Error messages raised here never include a name.
"""

from __future__ import annotations

import secrets
import sqlite3
from datetime import date
from pathlib import Path

from core.config import PROJECT_ROOT, Config, check_identity_dir
from core.db import connect, migrate
from core.text import normalise_name

__all__ = ["normalise_name"]  # re-exported for callers already using it from here

IDENTITY_MIGRATIONS = Path(__file__).resolve().parent / "migrations"
IDENTITY_FILE = "identity.db"

# No 0/O or 1/I, so an ID read aloud or off a screen is unambiguous.
_ID_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_ID_LENGTH = 6


class IdentityError(RuntimeError):
    """Identity rule broken. The message never contains a name."""


def new_publisher_id() -> str:
    """Random opaque ID such as P7KQ2MX. Never derived from a name (a hash could be reversed with a list of names)."""
    return "P" + "".join(secrets.choice(_ID_ALPHABET) for _ in range(_ID_LENGTH))


class IdentityStore:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> IdentityStore:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # People and aliases -------------------------------------------------------------------------------------------

    def add_person(self, display_name: str) -> str:
        """Create a person with a fresh random ID; their display name becomes their first alias."""
        norm = normalise_name(display_name)
        if not norm:
            raise IdentityError("display name is empty after normalising.")
        if self.resolve(display_name) is not None:
            raise IdentityError("that name already matches an existing person.")
        with self._conn:
            publisher_id = self._unused_id()
            self._conn.execute(
                "INSERT INTO people (publisher_id, display_name) VALUES (?, ?)", (publisher_id, display_name)
            )
            self._conn.execute(
                "INSERT INTO aliases (alias_norm, alias_text, publisher_id) VALUES (?, ?, ?)",
                (norm, display_name, publisher_id),
            )
        return publisher_id

    def add_alias(self, alias_text: str, publisher_id: str) -> None:
        norm = normalise_name(alias_text)
        if not norm:
            raise IdentityError("alias is empty after normalising.")
        existing = self.resolve(alias_text)
        if existing is not None and existing != publisher_id:
            raise IdentityError(f"that alias already belongs to {existing}.")
        if self._conn.execute("SELECT 1 FROM people WHERE publisher_id = ?", (publisher_id,)).fetchone() is None:
            raise IdentityError(f"unknown publisher_id {publisher_id}.")
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO aliases (alias_norm, alias_text, publisher_id) VALUES (?, ?, ?)",
                (norm, alias_text, publisher_id),
            )

    def resolve(self, name: str) -> str | None:
        """publisher_id for a name (via its normalised alias), or None if unmatched."""
        row = self._conn.execute(
            "SELECT publisher_id FROM aliases WHERE alias_norm = ?", (normalise_name(name),)
        ).fetchone()
        return row[0] if row else None

    def display_name(self, publisher_id: str) -> str | None:
        """For the Groups and Import screens only (masked by default there)."""
        row = self._conn.execute("SELECT display_name FROM people WHERE publisher_id = ?", (publisher_id,)).fetchone()
        return row[0] if row else None

    # Unmatched names from imports ---------------------------------------------------------------------------------

    def record_unmatched(self, name: str, seen_on: date, rows: int = 1) -> None:
        norm = normalise_name(name)
        if not norm:
            return
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO import_unmatched (name_norm, name_text, first_seen, row_count) VALUES (?, ?, ?, ?)
                ON CONFLICT (name_norm) DO UPDATE SET
                    row_count  = row_count + excluded.row_count,
                    first_seen = min(first_seen, excluded.first_seen)
                """,
                (norm, name, seen_on.isoformat(), rows),
            )

    def set_unmatched(self, name: str, seen_on: date, rows: int) -> None:
        """Like record_unmatched, but the row count is replaced: a history import is a full snapshot."""
        norm = normalise_name(name)
        if not norm:
            return
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO import_unmatched (name_norm, name_text, first_seen, row_count) VALUES (?, ?, ?, ?)
                ON CONFLICT (name_norm) DO UPDATE SET
                    row_count  = excluded.row_count,
                    first_seen = min(first_seen, excluded.first_seen)
                """,
                (norm, name, seen_on.isoformat(), rows),
            )

    def unmatched_count(self) -> int:
        """Name-free count, safe for inspect output."""
        return self._conn.execute("SELECT count(*) FROM import_unmatched WHERE resolution IS NULL").fetchone()[0]

    # Leak scanning ------------------------------------------------------------------------------------------------

    def known_names(self) -> set[str]:
        """Every display name and alias, for the leak scanner. Never print or log the result."""
        names = {row[0] for row in self._conn.execute("SELECT display_name FROM people")}
        names |= {row[0] for row in self._conn.execute("SELECT alias_text FROM aliases")}
        names |= {row[0] for row in self._conn.execute("SELECT name_text FROM import_unmatched")}
        return {n for n in names if n.strip()}

    def labelled_names(self) -> dict[str, str]:
        """Every known name mapped to a safe label (its publisher_id, or "unmatched-N"). Never print the keys."""
        labels: dict[str, str] = {}
        for row in self._conn.execute("SELECT display_name, publisher_id FROM people"):
            labels[row[0]] = row[1]
        for row in self._conn.execute("SELECT alias_text, publisher_id FROM aliases"):
            labels.setdefault(row[0], row[1])
        for i, row in enumerate(self._conn.execute("SELECT name_text FROM import_unmatched ORDER BY rowid"), 1):
            labels.setdefault(row[0], f"unmatched-{i}")
        return {name: label for name, label in labels.items() if name.strip()}

    # Internal -----------------------------------------------------------------------------------------------------

    def _unused_id(self) -> str:
        for _ in range(100):
            candidate = new_publisher_id()
            if self._conn.execute("SELECT 1 FROM people WHERE publisher_id = ?", (candidate,)).fetchone() is None:
                return candidate
        raise IdentityError("could not find an unused publisher_id.")


def open_identity(identity_dir: Path, *, app_mode: str = "normal", project_root: Path = PROJECT_ROOT) -> IdentityStore:
    """Open (and migrate) identity.db in identity_dir. Refused in demo mode and inside the project folder."""
    if app_mode == "demo":
        raise IdentityError("APP_MODE=demo: identity.db is not opened.")
    check_identity_dir(identity_dir, project_root)
    identity_dir.mkdir(parents=True, exist_ok=True)
    conn = connect(identity_dir / IDENTITY_FILE)
    migrate(conn, IDENTITY_MIGRATIONS)
    return IdentityStore(conn)


def open_identity_readonly(identity_dir: Path, *, app_mode: str = "normal") -> IdentityStore | None:
    """Open an existing identity.db read-only, for the leak scanner. Returns None if there is none; never creates it."""
    if app_mode == "demo":
        raise IdentityError("APP_MODE=demo: identity.db is not opened.")
    path = identity_dir / IDENTITY_FILE
    if not path.is_file():
        return None
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return IdentityStore(conn)


def open_identity_from_config(cfg: Config) -> IdentityStore:
    return open_identity(cfg.identity_dir, app_mode=cfg.app_mode)
