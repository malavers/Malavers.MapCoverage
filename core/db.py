"""SQLite connections and numbered migrations. Opens coverage.db; identity.db is opened only by core.identity."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from core.config import PROJECT_ROOT, Config

COVERAGE_MIGRATIONS = PROJECT_ROOT / "db" / "migrations"
_MIGRATION_FILE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


# Columns added to migration 0003 after some databases had already applied it (8 December 2026). Migrations never
# re-run, so these are added here when missing. New columns go in a new migration file, never into an applied one.
_LATE_COLUMNS = [
    ("assignments", "handover", "INTEGER NOT NULL DEFAULT 0 CHECK (handover IN (0, 1))"),
    ("history_problems", "severity", "TEXT NOT NULL DEFAULT 'red' CHECK (severity IN ('red', 'yellow'))"),
    # 0004 was first applied (9 December 2026) with a column role_work, later renamed checkout_role.
    ("assignments", "checkout_role", "TEXT"),
]
_GONE_COLUMNS = [("assignments", "role_work")]  # from that first 0004; nothing reads it


def _add_late_columns(conn: sqlite3.Connection) -> None:
    for table, column, ddl in _LATE_COLUMNS:
        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if columns and column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
            conn.commit()
    for table, column in _GONE_COLUMNS:
        if column in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
            conn.commit()


class BoundaryError(RuntimeError):
    """A database path breaks the two-file split (brief 2a)."""


def connect(path: Path) -> sqlite3.Connection:
    """Open a SQLite file with foreign keys on and rows addressable by column name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def migrate(conn: sqlite3.Connection, migrations_dir: Path) -> list[str]:
    """Apply numbered .sql files not yet applied, in order. Returns the versions applied now."""
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    applied = []
    for file in sorted(migrations_dir.glob("*.sql")):
        match = _MIGRATION_FILE.match(file.name)
        if not match:
            raise ValueError(f"migration file name must look like 0001_name.sql: {file.name}")
        version = match.group(1)
        if version in done:
            continue
        sql = file.read_text(encoding="utf-8")
        try:
            conn.executescript(
                f"BEGIN;\n{sql}\n"
                f"INSERT INTO schema_migrations (version, applied_at) VALUES ('{version}', datetime('now'));\n"
                "COMMIT;"
            )
        except sqlite3.Error:
            if conn.in_transaction:
                conn.rollback()
            raise
        applied.append(version)
    return applied


def open_coverage(path: Path, identity_dir: Path | None = None) -> sqlite3.Connection:
    """Open (and migrate) coverage.db. Refuses a path inside the identity folder."""
    if identity_dir is not None:
        ident = identity_dir.resolve()
        target = path.resolve()
        if target == ident or ident in target.parents:
            raise BoundaryError("coverage.db must not be inside the identity folder.")
    conn = connect(path)
    migrate(conn, COVERAGE_MIGRATIONS)
    _add_late_columns(conn)
    return conn


def open_coverage_from_config(cfg: Config) -> sqlite3.Connection:
    return open_coverage(cfg.coverage_db, cfg.identity_dir)
