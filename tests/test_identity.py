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
