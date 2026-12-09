"""core.identity, against synthetic names only (brief 13). Names here are invented."""

import re
from datetime import date
from pathlib import Path

import pytest

from core.identity import IdentityError, new_publisher_id, normalise_name, open_identity


@pytest.fixture
def store(tmp_path: Path):
    with open_identity(tmp_path / "identity") as s:
        yield s


def test_normalise_handles_case_accents_and_punctuation():
    assert normalise_name("  Zoë  O'Testa-Fakename ") == "zoe otesta fakename"
    assert normalise_name("ZOE OTESTA FAKENAME") == "zoe otesta fakename"
    assert normalise_name("Dr. Q. Placeholder") == "dr q placeholder"


def test_ids_are_random_and_well_formed():
    ids = {new_publisher_id() for _ in range(500)}
    assert len(ids) == 500
    assert all(re.fullmatch(r"P[2-9A-HJ-NP-Z]{6}", i) for i in ids)


def test_same_name_in_two_stores_gets_different_ids(tmp_path: Path):
    with open_identity(tmp_path / "a") as a, open_identity(tmp_path / "b") as b:
        assert a.add_person("Zzyzx Testperson") != b.add_person("Zzyzx Testperson")


def test_add_resolve_and_alias(store):
    pid = store.add_person("Zzyzx Testperson")
    assert store.resolve("zzyzx testperson") == pid
    assert store.resolve("Someone Else") is None
    store.add_alias("Zz. Testperson", pid)
    assert store.resolve("ZZ TESTPERSON") == pid
    assert store.display_name(pid) == "Zzyzx Testperson"


def test_duplicate_person_is_refused_without_naming_them(store):
    store.add_person("Zzyzx Testperson")
    with pytest.raises(IdentityError) as err:
        store.add_person("ZZYZX  TESTPERSON")
    assert "Zzyzx" not in str(err.value) and "zzyzx" not in str(err.value)


def test_alias_cannot_move_to_another_person(store):
    a = store.add_person("Quxley Fakename")
    b = store.add_person("Vexmor Placeholder")
    with pytest.raises(IdentityError):
        store.add_alias("quxley fakename", b)
    assert store.resolve("Quxley Fakename") == a


def test_unmatched_names_accumulate(store):
    store.record_unmatched("Wobbleton Madeup", date(2026, 3, 1))
    store.record_unmatched("wobbleton madeup", date(2026, 1, 5), rows=2)
    assert store.unmatched_count() == 1
    assert "Wobbleton Madeup" in store.known_names()


def test_known_names_include_aliases(store):
    pid = store.add_person("Zzyzx Testperson")
    store.add_alias("Zed Testperson", pid)
    assert {"Zzyzx Testperson", "Zed Testperson"} <= store.known_names()


def test_demo_mode_refuses_identity(tmp_path: Path):
    with pytest.raises(IdentityError):
        open_identity(tmp_path / "identity", app_mode="demo")
    assert not (tmp_path / "identity").exists()


def test_identity_inside_project_is_refused():
    from core.config import PROJECT_ROOT, ConfigError

    with pytest.raises(ConfigError):
        open_identity(PROJECT_ROOT / "identity")


def test_choices_for_unmatched_names(store):
    member = store.add_person("Wobbleton Madeup")
    store.add_person("Quxley Fakename")
    for name in ("Wobbleton Madeupp", "Bob Fakename", "Jan Notreal", "Area Placeholder", "Ann Later"):
        store.record_unmatched(name, date(2025, 1, 1), rows=3)
    keys = {r["name"]: r["key"] for r in store.unmatched()}
    assert store.suggest("Wobbleton Madeupp") == member  # close spelling
    assert store.suggest("Bob Fakename") == store.resolve("Quxley Fakename")  # the only member with that surname
    assert store.suggest("Jan Notreal") is None

    store.choose(keys["Wobbleton Madeupp"], "alias", member)
    store.choose(keys["Jan Notreal"], "moved")
    store.choose(keys["Area Placeholder"], "role", "co")
    assert store.resolve("Wobbleton Madeupp") == member
    former = store.resolve("Jan Notreal")
    assert former and former not in {pid for pid, _ in store.members()}  # moved away
    assert former in {pid for pid, _ in store.members(moved=True)} and store.moved_ids() == {former}
    store.move_back(former)
    assert former in {pid for pid, _ in store.members()} and not store.moved_ids()
    assert {r["name"] for r in store.unmatched()} == {"Bob Fakename", "Ann Later"} and store.unmatched_count() == 2
    assert store.resolutions()["area placeholder"] == "role:co"
    assert "Area Placeholder" not in store.known_names()  # a role title is not a name for the leak check
    assert "Area Placeholder" not in store.labelled_names()
    assert "Ann Later" in store.known_names()
    with pytest.raises(IdentityError):
        store.choose(keys["Area Placeholder"], "moved")  # already chosen
    with pytest.raises(IdentityError):
        store.choose(keys["Bob Fakename"], "alias")  # no person given
    with pytest.raises(IdentityError):
        store.choose(keys["Bob Fakename"], "role", "nope")  # unknown role
    with pytest.raises(IdentityError):
        store.choose(keys["Bob Fakename"], "ignore")  # no longer a choice


_EARLY_0002 = """
CREATE TABLE import_unmatched_new (
    name_norm TEXT PRIMARY KEY, name_text TEXT NOT NULL, first_seen TEXT NOT NULL, row_count INTEGER NOT NULL DEFAULT 0,
    resolution TEXT CHECK (resolution IN ('alias', 'former_other', 'role', 'ignore')),
    publisher_id TEXT REFERENCES people (publisher_id), resolved_on TEXT
) STRICT;
INSERT INTO import_unmatched_new (name_norm, name_text, first_seen, row_count, resolution)
SELECT name_norm, name_text, first_seen, row_count, resolution FROM import_unmatched ORDER BY rowid;
DROP TABLE import_unmatched;
ALTER TABLE import_unmatched_new RENAME TO import_unmatched;
"""


def test_a_database_with_the_early_0002_is_repaired(tmp_path: Path):
    """0002 changed after it was first applied (9 December 2026): the early form must be brought up to date."""
    import shutil

    from core.db import connect, migrate
    from core.identity import IDENTITY_MIGRATIONS

    early = tmp_path / "early"
    early.mkdir()
    shutil.copy(IDENTITY_MIGRATIONS / "0001_identity.sql", early)
    (early / "0002_name_choices.sql").write_text(_EARLY_0002)
    conn = connect(tmp_path / "identity" / "identity.db")
    migrate(conn, early)
    conn.executescript("""
        INSERT INTO people VALUES ('P2', 'Fake Gone', 0), ('P3', 'Fake Here', 1);
        INSERT INTO aliases VALUES ('fake gone', 'Fake Gone', 'P2'), ('fake here', 'Fake Here', 'P3');
        INSERT INTO import_unmatched VALUES
            ('fake gone', 'Fake Gone', '2025-01-01', 3, 'former_other', 'P2', '2026-12-09'),
            ('area placeholder', 'Area Placeholder', '2025-01-01', 2, 'role', NULL, '2026-12-09'),
            ('ann later', 'Ann Later', '2025-01-01', 1, 'ignore', NULL, '2026-12-09'),
            ('bob open', 'Bob Open', '2025-01-01', 1, NULL, NULL, NULL);
    """)
    conn.close()
    with open_identity(tmp_path / "identity") as store:
        assert store.moved_ids() == {"P2"}
        assert store.resolutions() == {"fake gone": "moved", "area placeholder": "role:co"}
        assert {r["name"] for r in store.unmatched()} == {"Ann Later", "Bob Open"}  # ignore is no longer a choice
        assert [pid for pid, _ in store.members()] == ["P3"]
    with open_identity(tmp_path / "identity") as store:  # a second open changes nothing
        assert store.unmatched_count() == 2
