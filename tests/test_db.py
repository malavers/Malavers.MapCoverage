import re
import sqlite3
from pathlib import Path

import pytest

from core.db import BoundaryError, connect, migrate, open_coverage

# Column names that would mean a person's name had got into coverage.db (brief 2a). map_name is a map, not a person.
NAME_LIKE = re.compile(r"(^|_)(name|names|alias|aliases|surname|conductor|publisher_text|person)($|_)")
ALLOWED_NAME_COLUMNS = {"map_name"}


def test_coverage_migrates_and_is_idempotent(tmp_path: Path):
    conn = open_coverage(tmp_path / "coverage.db")
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"maps", "publishers", "assignments", "group_membership", "day_leaders", "data_loads"} <= tables
    assert migrate(conn, Path(__file__).resolve().parent.parent / "db" / "migrations") == []


def test_coverage_has_no_name_columns(tmp_path: Path):
    conn = open_coverage(tmp_path / "coverage.db")
    offenders = []
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
        for col in conn.execute(f"PRAGMA table_info({table})"):
            name = col["name"]
            if NAME_LIKE.search(name) and name not in ALLOWED_NAME_COLUMNS:
                offenders.append(f"{table}.{name}")
    assert offenders == []


def test_group_labels_are_seeded_without_names(tmp_path: Path):
    conn = open_coverage(tmp_path / "coverage.db")
    labels = {r["group_key"]: r["label"] for r in conn.execute("SELECT group_key, label FROM group_labels")}
    assert labels["WEEKDAYS"] == "Weekday groups (combined)"
    assert labels["PRE"] == "Before group records"


def test_basis_labels_are_enforced(tmp_path: Path):
    conn = open_coverage(tmp_path / "coverage.db")
    conn.execute("INSERT INTO maps (map_number, map_name) VALUES ('T-1', 'Test map')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO assignments (map_number, check_out, status, group_basis) "
            "VALUES ('T-1', '2026-01-02', 'returned', 'probably')"
        )


def test_coverage_inside_identity_folder_is_refused(tmp_path: Path):
    with pytest.raises(BoundaryError):
        open_coverage(tmp_path / "ident" / "coverage.db", identity_dir=tmp_path / "ident")


def test_failed_migration_rolls_back(tmp_path: Path):
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_ok.sql").write_text("CREATE TABLE a (x INTEGER);")
    (migrations / "0002_bad.sql").write_text("CREATE TABLE b (x INTEGER); THIS IS NOT SQL;")
    conn = connect(tmp_path / "t.db")
    with pytest.raises(sqlite3.Error):
        migrate(conn, migrations)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "a" in tables and "b" not in tables
    assert [r[0] for r in conn.execute("SELECT version FROM schema_migrations")] == ["0001"]


def test_late_columns_are_added_to_a_database_migrated_before_them(tmp_path):
    import sqlite3

    from core.db import open_coverage

    path = tmp_path / "coverage.db"
    open_coverage(path).close()
    conn = sqlite3.connect(path)  # make it look like 0003 was applied before the columns were added to it
    conn.execute("ALTER TABLE history_problems DROP COLUMN severity")
    conn.execute("ALTER TABLE assignments DROP COLUMN handover")
    conn.commit()
    conn.close()
    conn = open_coverage(path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(history_problems)")}
    cols |= {r[1] for r in conn.execute("PRAGMA table_info(assignments)")}
    conn.close()
    assert {"severity", "handover"} <= cols


def test_the_early_0004_column_is_renamed(tmp_path):
    """0004 first added assignments.role_work (9 December 2026); it is now checkout_role."""
    path = tmp_path / "coverage.db"
    open_coverage(path).close()
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE assignments DROP COLUMN checkout_role")
    conn.execute("ALTER TABLE assignments ADD COLUMN role_work TEXT CHECK (role_work IN ('co_visit'))")
    conn.commit()
    conn.close()
    conn = open_coverage(path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(assignments)")}
    conn.close()
    assert "checkout_role" in cols and "role_work" not in cols


def test_group_labels_use_the_standard_form(tmp_path: Path):
    conn = open_coverage(tmp_path / "coverage.db")
    labels = {r["group_key"]: r["label"] for r in conn.execute("SELECT group_key, label FROM group_labels")}
    assert labels["WED"] == "Group: Wednesday"
    assert labels["SUN"] == "Group: Sunday"
