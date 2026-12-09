"""The ONLY code allowed to open identity.db (brief 2a).

Names come in from the parsers and leave as opaque publisher_id values. Nothing outside the allow-list in
pyproject.toml ([tool.ruff.lint.per-file-ignores], rule TID251) may import this package; tests/test_boundary.py
enforces the same list. Error messages raised here never include a name.
"""

from __future__ import annotations

import difflib
import secrets
import sqlite3
from datetime import date
from pathlib import Path

from core.config import PROJECT_ROOT, Config, check_identity_dir
from core.db import connect, migrate
from core.roles import ROLES
from core.text import normalise_name

__all__ = ["normalise_name"]  # re-exported for callers already using it from here

IDENTITY_MIGRATIONS = Path(__file__).resolve().parent / "migrations"
IDENTITY_FILE = "identity.db"

# No 0/O or 1/I, so an ID read aloud or off a screen is unambiguous.
_ID_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_ID_LENGTH = 6
_NOT_ROLE = "WHERE resolution IS NOT 'role'"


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

    def unmatched(self, *, open_only: bool = True) -> list[dict]:
        """Unmatched names with their key (rowid), most rows first. Names: for the Import screen only."""
        where = "WHERE resolution IS NULL" if open_only else ""
        rows = self._conn.execute(
            f"SELECT rowid, name_norm, name_text, first_seen, row_count, resolution, publisher_id "  # noqa: S608
            f"FROM import_unmatched {where} ORDER BY row_count DESC, name_norm"
        )
        return [
            dict(zip(("key", "norm", "name", "first_seen", "rows", "resolution", "publisher_id"), r, strict=True))
            for r in rows
        ]

    def members(self, *, moved: bool = False) -> list[tuple[str, str]]:
        """(publisher_id, display_name) of people in the congregation (or moved away), by name. Import screen only."""
        where = "moved_on IS NOT NULL" if moved else "moved_on IS NULL"
        rows = self._conn.execute(f"SELECT publisher_id, display_name FROM people WHERE {where}")  # noqa: S608
        return sorted(((r[0], r[1]) for r in rows), key=lambda r: normalise_name(r[1]))

    def moved_ids(self) -> set[str]:
        """publisher_ids of people marked Moved (no longer in this congregation)."""
        return {r[0] for r in self._conn.execute("SELECT publisher_id FROM people WHERE moved_on IS NOT NULL")}

    def move_back(self, publisher_id: str) -> None:
        """A moved person is in the congregation again (seen on the groups page or a schedule)."""
        with self._conn:
            self._conn.execute("UPDATE people SET moved_on = NULL WHERE publisher_id = ?", (publisher_id,))

    def suggest(self, name: str) -> str | None:
        """A likely match for an unmatched name: a close spelling, or the only member with the same surname."""
        norm = normalise_name(name)
        aliases = list(
            self._conn.execute(
                "SELECT a.alias_norm, a.publisher_id FROM aliases a JOIN people p USING "
                "(publisher_id) WHERE p.moved_on IS NULL"
            )
        )
        close = difflib.get_close_matches(norm, [a for a, _ in aliases], n=1, cutoff=0.85)
        if close:
            return dict(aliases)[close[0]]
        words = norm.split()
        if len(words) < 2:
            return None
        same_surname = {pid for alias, pid in aliases if alias.split()[-1:] == words[-1:]}
        return same_surname.pop() if len(same_surname) == 1 else None

    def resolutions(self) -> dict[str, str]:
        """name_norm -> choice ('alias', 'moved', or 'role:<code>'), for names that were given one."""
        rows = self._conn.execute(
            "SELECT name_norm, resolution, role_code FROM import_unmatched WHERE resolution IS NOT NULL"
        )
        return {r[0]: f"role:{r[2]}" if r[1] == "role" else r[1] for r in rows}

    def choose(self, key: int, choice: str, target: str | None = None, on: date | None = None) -> None:
        """Record a choice for an unmatched name (key = its rowid).

        'alias' merges it into the person target (a publisher_id); 'moved' creates a person marked as no longer in
        this congregation (moved_on); 'role' marks it as the role target (a code in core.roles.ROLES).
        """
        row = self._conn.execute(
            "SELECT name_text, resolution FROM import_unmatched WHERE rowid = ?", (key,)
        ).fetchone()
        if row is None:
            raise IdentityError("unknown unmatched-name key.")
        if row[1] is not None:
            raise IdentityError("that name already has a choice.")
        name, publisher_id, role_code = row[0], None, None
        if choice == "alias":
            if not target:
                raise IdentityError("a merge needs a person.")
            self.add_alias(name, target)
            publisher_id = target
        elif choice == "moved":
            publisher_id = self.add_person(name)
            with self._conn:
                self._conn.execute(
                    "UPDATE people SET moved_on = ? WHERE publisher_id = ?",
                    ((on or date.today()).isoformat(), publisher_id),
                )
        elif choice == "role":
            if target not in ROLES:
                raise IdentityError("unknown role.")
            role_code = target
        else:
            raise IdentityError(f"unknown choice {choice!r}.")
        with self._conn:
            self._conn.execute(
                "UPDATE import_unmatched SET resolution = ?, publisher_id = ?, role_code = ?, resolved_on = ? "
                "WHERE rowid = ?",
                (choice, publisher_id, role_code, (on or date.today()).isoformat(), key),
            )

    # Leak scanning ------------------------------------------------------------------------------------------------
    # Role titles (resolution 'role') are not people, so the leak check skips them (decisions log, role titles).

    def known_names(self) -> set[str]:
        """Every display name and alias, for the leak scanner. Never print or log the result."""
        names = {row[0] for row in self._conn.execute("SELECT display_name FROM people")}
        names |= {row[0] for row in self._conn.execute("SELECT alias_text FROM aliases")}
        names |= {row[0] for row in self._conn.execute(f"SELECT name_text FROM import_unmatched {_NOT_ROLE}")}
        return {n for n in names if n.strip()}

    def labelled_names(self) -> dict[str, str]:
        """Every known name mapped to a safe label (its publisher_id, or "unmatched-N"). Never print the keys."""
        labels: dict[str, str] = {}
        for row in self._conn.execute("SELECT display_name, publisher_id FROM people"):
            labels[row[0]] = row[1]
        for row in self._conn.execute("SELECT alias_text, publisher_id FROM aliases"):
            labels.setdefault(row[0], row[1])
        unmatched = self._conn.execute(f"SELECT name_text FROM import_unmatched {_NOT_ROLE} ORDER BY rowid")
        for i, row in enumerate(unmatched, 1):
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
    _repair_early_0002(conn)
    return IdentityStore(conn)


def _repair_early_0002(conn: sqlite3.Connection) -> None:
    """Migration 0002 was changed after some databases had applied it (9 December 2026); bring those up to date.

    The early form kept people.active (0 = former), had no people.moved_on or import_unmatched.role_code, and allowed
    the choices 'former_other' and 'ignore'. Now: moved_on, role_code, and the choices alias, moved, role.
    Migrations never re-run, so this runs on every open and does nothing once the database is current.
    """
    people = {row[1] for row in conn.execute("PRAGMA table_info(people)")}
    with conn:
        if "moved_on" not in people:
            conn.execute("ALTER TABLE people ADD COLUMN moved_on TEXT")
        if "active" in people:
            conn.execute(
                "UPDATE people SET moved_on = coalesce((SELECT max(resolved_on) FROM import_unmatched u "
                "WHERE u.publisher_id = people.publisher_id), date('now')) WHERE active = 0"
            )
            conn.execute("ALTER TABLE people DROP COLUMN active")
        table_sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'import_unmatched'").fetchone()[0]
        if "'moved'" not in table_sql or "role_code" not in table_sql:
            columns = {row[1] for row in conn.execute("PRAGMA table_info(import_unmatched)")}
            role_code = "role_code" if "role_code" in columns else "CASE resolution WHEN 'role' THEN 'co' END"
            conn.execute(
                """
                CREATE TABLE import_unmatched_new (
                    name_norm     TEXT    PRIMARY KEY,
                    name_text     TEXT    NOT NULL,
                    first_seen    TEXT    NOT NULL,
                    row_count     INTEGER NOT NULL DEFAULT 0,
                    resolution    TEXT    CHECK (resolution IN ('alias', 'moved', 'role')),
                    publisher_id  TEXT    REFERENCES people (publisher_id),
                    role_code     TEXT,
                    resolved_on   TEXT
                ) STRICT
                """
            )
            conn.execute(
                f"""
                INSERT INTO import_unmatched_new
                SELECT name_norm, name_text, first_seen, row_count,
                       CASE resolution WHEN 'former_other' THEN 'moved' WHEN 'ignore' THEN NULL ELSE resolution END,
                       CASE WHEN resolution = 'ignore' THEN NULL ELSE publisher_id END,
                       {role_code},
                       CASE WHEN resolution = 'ignore' THEN NULL ELSE resolved_on END
                FROM import_unmatched ORDER BY rowid
                """  # noqa: S608 - role_code is one of two fixed strings
            )
            conn.execute("DROP TABLE import_unmatched")
            conn.execute("ALTER TABLE import_unmatched_new RENAME TO import_unmatched")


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
