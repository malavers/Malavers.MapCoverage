"""The vault: encrypt, open, status, conflicts, the hook's encryption check, the git step. Synthetic data only."""

import io
import json
import subprocess
import zipfile
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from core.check_leaks import VAULT_PATH, check_staged, load_names
from core.config import PROJECT_ROOT, load_config
from core.identity import open_identity
from core.vault import (
    CONFLICT,
    EMPTY,
    IN_SYNC,
    LOCAL_CHANGED,
    MAGIC,
    VAULT_NEWER,
    Vault,
    VaultConflictError,
    VaultError,
    VaultPassphraseError,
    check_vault_bytes,
    encrypt,
    read_header,
)
from core.vault_git import publish_vault

CANARY = "Zzyzx Testperson"
PASS = "correct horse battery staple"
FAST_N = 2**14  # tests only; real vaults use 2**17


def make_laptop(root: Path, vault_file: Path) -> Vault:
    return Vault(private_dir=root / "private", vault_file=vault_file, scrypt_n=FAST_N)


def add_data(vault: Vault, extra: str = "") -> None:
    with open_identity(vault.private_dir / "identity", project_root=vault.private_dir.parent) as store:
        store.add_person(CANARY + extra)
    (vault.private_dir / "coverage.db").write_bytes(b"SQLite format 3\x00 synthetic coverage " + extra.encode())


@pytest.fixture
def shared(tmp_path: Path) -> Path:
    return tmp_path / "repo" / "vault" / "mapcoverage.vault"


@pytest.fixture
def laptop_a(tmp_path: Path, shared: Path) -> Vault:
    return make_laptop(tmp_path / "a", shared)


@pytest.fixture
def laptop_b(tmp_path: Path, shared: Path) -> Vault:
    return make_laptop(tmp_path / "b", shared)


def test_round_trip_between_laptops(laptop_a: Vault, laptop_b: Vault):
    assert laptop_a.status().state == EMPTY
    add_data(laptop_a)
    assert laptop_a.status().state == LOCAL_CHANGED  # first save

    laptop_a.save(PASS)
    assert laptop_a.status().state == IN_SYNC
    assert laptop_b.status().state == VAULT_NEWER  # a new laptop with no data

    laptop_b.open(PASS)
    assert laptop_b.status().state == IN_SYNC
    for rel in ("identity/identity.db", "coverage.db"):
        assert (laptop_b.private_dir / rel).read_bytes() == (laptop_a.private_dir / rel).read_bytes()


def test_vault_file_holds_no_names_and_looks_encrypted(laptop_a: Vault):
    add_data(laptop_a)
    laptop_a.save(PASS)
    blob = laptop_a.vault_file.read_bytes()
    assert blob.startswith(MAGIC)
    assert CANARY.encode() not in blob and b"SQLite format 3" not in blob
    assert check_vault_bytes(blob, strict_kdf=False) is None
    header = read_header(laptop_a.vault_file)
    assert set(header.raw) == {"format", "cipher", "kdf", "nonce", "vault_id", "saved_at"}


def test_wrong_passphrase_is_refused_and_changes_nothing(laptop_a: Vault, laptop_b: Vault):
    add_data(laptop_a)
    laptop_a.save(PASS)
    with pytest.raises(VaultPassphraseError):
        laptop_b.open("not the passphrase")
    assert not (laptop_b.private_dir / "coverage.db").exists()


def test_save_needs_the_same_passphrase_as_the_existing_vault(laptop_a: Vault):
    add_data(laptop_a)
    laptop_a.save(PASS)
    (laptop_a.private_dir / "coverage.db").write_bytes(b"changed")
    with pytest.raises(VaultPassphraseError):
        laptop_a.save("a different passphrase")


def test_first_save_needs_a_long_passphrase(laptop_a: Vault):
    add_data(laptop_a)
    with pytest.raises(VaultError, match="at least"):
        laptop_a.save("short")


def test_nothing_to_save_without_data(laptop_a: Vault):
    with pytest.raises(VaultError, match="no data"):
        laptop_a.save(PASS)


def test_conflict_is_refused_unless_forced_and_keeps_previous(laptop_a: Vault, laptop_b: Vault):
    add_data(laptop_a)
    laptop_a.save(PASS)
    laptop_b.open(PASS)

    (laptop_a.private_dir / "coverage.db").write_bytes(b"work done on laptop A")
    laptop_a.save(PASS)
    (laptop_b.private_dir / "coverage.db").write_bytes(b"work done on laptop B")
    assert laptop_b.status().state == CONFLICT

    with pytest.raises(VaultConflictError):
        laptop_b.open(PASS)
    with pytest.raises(VaultConflictError):
        laptop_b.save(PASS)

    laptop_b.open(PASS, force=True)
    assert (laptop_b.private_dir / "coverage.db").read_bytes() == b"work done on laptop A"
    assert (laptop_b.private_dir / "previous" / "coverage.db").read_bytes() == b"work done on laptop B"
    assert laptop_b.status().state == IN_SYNC


def test_laptop_with_data_but_no_history_is_a_conflict(laptop_a: Vault, laptop_b: Vault):
    add_data(laptop_a)
    laptop_a.save(PASS)
    add_data(laptop_b, extra=" B")
    assert laptop_b.status().state == CONFLICT


def test_vault_member_missing_is_removed_locally(laptop_a: Vault, laptop_b: Vault):
    add_data(laptop_a)
    (laptop_a.private_dir / "coverage.db").unlink()
    laptop_a.save(PASS)
    laptop_b.private_dir.mkdir(parents=True)
    laptop_b.open(PASS)
    assert not (laptop_b.private_dir / "coverage.db").exists()
    assert (laptop_b.private_dir / "identity" / "identity.db").exists()


def test_database_being_written_is_refused(laptop_a: Vault):
    add_data(laptop_a)
    (laptop_a.private_dir / "coverage.db-journal").write_bytes(b"")
    with pytest.raises(VaultError, match="being written"):
        laptop_a.save(PASS)


def test_edited_header_is_detected(laptop_a: Vault, laptop_b: Vault):
    add_data(laptop_a)
    laptop_a.save(PASS)
    blob = laptop_a.vault_file.read_bytes()
    laptop_a.vault_file.write_bytes(blob.replace(b'"saved_at":"2', b'"saved_at":"1', 1))
    with pytest.raises(VaultPassphraseError):
        laptop_b.open(PASS)


def test_demo_mode_does_not_use_the_vault(monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    cfg = replace(load_config(PROJECT_ROOT / "config.example.toml"), app_mode="demo")
    with pytest.raises(VaultError, match="demo"):
        Vault.from_config(cfg)


def test_config_points_at_the_committed_vault_file(monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    cfg = load_config(PROJECT_ROOT / "config.example.toml")
    assert cfg.vault_file == PROJECT_ROOT / "vault" / "mapcoverage.vault"


# ---- the hook's check ---------------------------------------------------------------------------------------------


def _fake_vault(body: bytes, n: int = 2**17) -> bytes:
    """A real header in front of a body that is not ciphertext."""
    real, _ = encrypt(b"x", PASS, scrypt_n=FAST_N)
    end = len(MAGIC) + 4 + int.from_bytes(real[len(MAGIC) : len(MAGIC) + 4], "big")
    header = json.loads(real[len(MAGIC) + 4 : end])
    header["kdf"]["n"] = n
    hb = json.dumps(header).encode()
    return MAGIC + len(hb).to_bytes(4, "big") + hb + body


def test_check_rejects_plain_or_weak_content():
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as zf:
        zf.writestr("coverage.db", b"rows " * 2000)
    assert "not a vault" in check_vault_bytes(b"SQLite format 3\x00 ...")
    assert "zip" in check_vault_bytes(_fake_vault(zipped.getvalue()))
    assert "database" in check_vault_bytes(_fake_vault(b"xx SQLite format 3\x00" + b"\x00" * 64))
    assert "does not look encrypted" in check_vault_bytes(_fake_vault(b"plain text, not random " * 400))
    assert "too weak" in check_vault_bytes(_fake_vault(b"\x01" * 32, n=2**10))


def test_hook_lets_a_real_vault_through_and_blocks_a_fake(tmp_path: Path, laptop_a: Vault):
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    add_data(laptop_a)
    laptop_a.save(PASS)
    real = laptop_a.vault_file.read_bytes()
    # FAST_N is below the hook's floor, so build the real-strength one the hook expects
    strong, _ = encrypt(b"zip bytes " * 1000, PASS)
    names = load_names(laptop_a.private_dir / "identity")

    (repo / VAULT_PATH).write_bytes(strong)
    subprocess.run(["git", "add", VAULT_PATH], cwd=repo, check=True)
    blocked, result = check_staged(repo, names)
    assert blocked == [] and result.clean

    (repo / VAULT_PATH).write_bytes(_fake_vault(b"plain text, not random " * 400))
    subprocess.run(["git", "add", VAULT_PATH], cwd=repo, check=True)
    blocked, _ = check_staged(repo, names)
    assert blocked and "not a properly encrypted vault" in blocked[0]
    assert CANARY.encode() not in real


# ---- the git step -------------------------------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def test_publish_commits_only_the_vault_file(tmp_path: Path, laptop_a: Vault):
    repo = laptop_a.vault_file.parent.parent
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "Test")  # this throwaway test repo only
    _git(repo, "config", "user.email", "123+test@users.noreply.github.com")
    (repo / "other.txt").write_text("staged but not part of the vault commit")
    _git(repo, "add", "other.txt")

    add_data(laptop_a)
    header = laptop_a.save(PASS, now=datetime(2026, 12, 7, 1, 0, tzinfo=UTC))
    result = publish_vault(laptop_a.vault_file, header.saved_at, repo=repo)

    assert result.committed and not result.pushed  # no remote in the test repo
    assert _git(repo, "log", "-1", "--format=%s").startswith("Vault: saved ")
    assert _git(repo, "show", "--name-only", "--format=", "HEAD").split() == [VAULT_PATH]
    assert "other.txt" in _git(repo, "diff", "--cached", "--name-only")  # still staged, not committed


def test_publish_refuses_a_non_personal_identity(tmp_path: Path, laptop_a: Vault):
    repo = laptop_a.vault_file.parent.parent
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "someone@example.com")
    add_data(laptop_a)
    header = laptop_a.save(PASS)
    result = publish_vault(laptop_a.vault_file, header.saved_at, repo=repo)
    assert not result.committed and "personal identity" in result.message
