"""The vault: both databases in one encrypted file, for moving between laptops (brief 2a).

`vault/mapcoverage.vault` holds `identity/identity.db` and `coverage.db` from the private folder, zipped and encrypted
with AES-256-GCM under a key derived from Michael's passphrase (scrypt). The passphrase is never written anywhere.

The vault treats both databases as sealed bytes: it never opens them with SQLite, so it never reads a name and stays
outside the identity boundary (only core/identity/ opens identity.db). Neither database uses a WAL, so a file with no
`-journal` or `-wal` beside it is complete.

File layout: MAGIC, 4-byte header length, header JSON (format, kdf, nonce, vault_id, saved_at; no names, no machine
names), then the ciphertext. The header is authenticated as associated data, so it cannot be edited unnoticed.

`private/vault-state.json` records which vault this laptop last opened or saved and the hash of each database at that
moment. That gives the status: in step, this laptop has changes, the vault is newer, or both (a conflict). One laptop
at a time: the databases cannot merge, so a conflict is refused unless the caller forces it, and the data replaced is
kept in `private/previous/` first.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import secrets
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"MCVAULT\x00"
FORMAT = 1
CIPHER = "AES-256-GCM"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**17, 8, 1  # about 0.25 s and 128 MB per derivation
MIN_SCRYPT_N = 2**14
MEMBERS = ("identity/identity.db", "coverage.db")  # paths inside the private folder
STATE_FILE = "vault-state.json"
PREVIOUS_DIR = "previous"
HEADER_KEYS = {"format", "cipher", "kdf", "nonce", "vault_id", "saved_at"}
KDF_KEYS = {"name", "n", "r", "p", "salt"}
MIN_PASSPHRASE = 12
_LEN_BYTES = 4


class VaultError(RuntimeError):
    """The vault cannot be opened or saved. Messages never contain data."""


class VaultPassphraseError(VaultError):
    """Wrong passphrase, or the file was changed."""


class VaultConflictError(VaultError):
    """Both this laptop and the vault changed since they were last in step."""


# Status values
EMPTY = "empty"  # no vault, no local data
IN_SYNC = "in_sync"
LOCAL_CHANGED = "local_changed"  # save to the vault (includes the first save)
VAULT_NEWER = "vault_newer"  # open the vault (includes a laptop with no data yet)
CONFLICT = "conflict"


@dataclass(frozen=True)
class Header:
    vault_id: str
    saved_at: datetime
    raw: dict


@dataclass(frozen=True)
class VaultStatus:
    state: str
    vault_saved_at: datetime | None
    local_has_data: bool
    synced_at: datetime | None  # when this laptop was last in step with a vault

    @property
    def vault_exists(self) -> bool:
        return self.vault_saved_at is not None


@dataclass(frozen=True)
class Vault:
    """The two places the vault works between."""

    private_dir: Path
    vault_file: Path
    scrypt_n: int = SCRYPT_N  # tests use a smaller value for speed

    @classmethod
    def from_config(cls, cfg) -> Vault:
        if cfg.is_demo:
            raise VaultError("demo mode: the vault is not used.")
        return cls(cfg.private_dir, cfg.vault_file)

    # ---- status -------------------------------------------------------------------------------------------------

    def status(self) -> VaultStatus:
        header = read_header(self.vault_file) if self.vault_file.exists() else None
        local = self._local_hashes()
        has_data = any(local.values())
        state = self._load_state()
        synced_at = _parse_time(state["synced_at"]) if state else None

        local_changed = has_data if state is None else state["files"] != local
        vault_moved = header is not None and (state is None or state["vault_id"] != header.vault_id)
        if header is None:
            result = LOCAL_CHANGED if has_data else EMPTY
        elif vault_moved and local_changed:
            result = CONFLICT
        elif vault_moved:
            result = VAULT_NEWER
        elif local_changed:
            result = LOCAL_CHANGED
        else:
            result = IN_SYNC
        return VaultStatus(result, header.saved_at if header else None, has_data, synced_at)

    # ---- save ---------------------------------------------------------------------------------------------------

    def save(self, passphrase: str, *, force: bool = False, now: datetime | None = None) -> Header:
        """Encrypt both databases into the vault file. Returns the new header."""
        status = self.status()
        if not status.local_has_data:
            raise VaultError("there is no data on this laptop to save.")
        if status.state == CONFLICT and not force:
            raise VaultConflictError(
                "the vault was saved on the other laptop after this laptop last opened it, and this laptop has "
                "changes too. Saving would replace the other laptop's work."
            )
        if self.vault_file.exists():
            decrypt(self.vault_file.read_bytes(), passphrase)  # same passphrase as before, or stop here
        elif len(passphrase) < MIN_PASSPHRASE:
            raise VaultError(f"use a passphrase of at least {MIN_PASSPHRASE} characters (keep it in Bitwarden).")

        members = {rel: data for rel in MEMBERS if (data := self._read_member(rel)) is not None}
        blob, header = encrypt(_zip(members), passphrase, now=now, scrypt_n=self.scrypt_n)
        _write_atomic(self.vault_file, blob)
        self._save_state(header, {rel: _sha(members.get(rel)) for rel in MEMBERS})
        return header

    # ---- open ---------------------------------------------------------------------------------------------------

    def open(self, passphrase: str, *, force: bool = False) -> Header:
        """Replace this laptop's databases with the vault's. Returns the vault's header."""
        if not self.vault_file.exists():
            raise VaultError("there is no vault file yet.")
        status = self.status()
        if status.state == CONFLICT and not force:
            raise VaultConflictError(
                "this laptop has changes that are not in the vault, and the vault was saved elsewhere since. "
                "Opening would replace this laptop's changes."
            )
        blob = self.vault_file.read_bytes()
        header = read_header_bytes(blob)
        members = _unzip(decrypt(blob, passphrase))

        incoming = {rel: _sha(members.get(rel)) for rel in MEMBERS}
        if status.local_has_data and incoming != self._local_hashes():
            self._keep_previous()
        for rel in MEMBERS:
            target = self.private_dir / rel
            if rel in members:
                _write_atomic(target, members[rel])
            elif target.exists():
                target.unlink()
        self._save_state(header, incoming)
        return header

    # ---- helpers ------------------------------------------------------------------------------------------------

    def _read_member(self, rel: str) -> bytes | None:
        path = self.private_dir / rel
        if not path.is_file():
            return None
        for side in ("-journal", "-wal"):
            if path.with_name(path.name + side).exists():
                raise VaultError(f"{rel} is being written to ({side} file present). Close other work and try again.")
        return path.read_bytes()

    def _local_hashes(self) -> dict[str, str | None]:
        return {rel: _sha(self._read_member(rel)) for rel in MEMBERS}

    def _keep_previous(self) -> None:
        """Copy this laptop's databases to private/previous/ before they are replaced (one copy kept)."""
        for rel in MEMBERS:
            data = self._read_member(rel)
            target = self.private_dir / PREVIOUS_DIR / rel
            if data is not None:
                _write_atomic(target, data)
            elif target.exists():
                target.unlink()

    def _load_state(self) -> dict | None:
        path = self.private_dir / STATE_FILE
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _save_state(self, header: Header, files: dict[str, str | None]) -> None:
        state = {
            "vault_id": header.vault_id,
            "saved_at": header.raw["saved_at"],
            "synced_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "files": files,
        }
        _write_atomic(self.private_dir / STATE_FILE, json.dumps(state, indent=2).encode())


# ---- format -------------------------------------------------------------------------------------------------------


def _key(passphrase: str, kdf: dict) -> bytes:
    salt = base64.b64decode(kdf["salt"])
    return Scrypt(salt=salt, length=32, n=kdf["n"], r=kdf["r"], p=kdf["p"]).derive(passphrase.encode("utf-8"))


def encrypt(
    plain: bytes, passphrase: str, *, now: datetime | None = None, scrypt_n: int = SCRYPT_N
) -> tuple[bytes, Header]:
    if not passphrase:
        raise VaultError("a passphrase is needed.")
    kdf = {"name": "scrypt", "n": scrypt_n, "r": SCRYPT_R, "p": SCRYPT_P, "salt": _b64(secrets.token_bytes(16))}
    nonce = secrets.token_bytes(12)
    raw = {
        "format": FORMAT,
        "cipher": CIPHER,
        "kdf": kdf,
        "nonce": _b64(nonce),
        "vault_id": secrets.token_hex(16),
        "saved_at": (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds"),
    }
    header_bytes = json.dumps(raw, separators=(",", ":"), sort_keys=True).encode()
    prefix = MAGIC + len(header_bytes).to_bytes(_LEN_BYTES, "big") + header_bytes
    cipher = AESGCM(_key(passphrase, kdf)).encrypt(nonce, plain, prefix)
    return prefix + cipher, _header(raw)


def decrypt(blob: bytes, passphrase: str) -> bytes:
    header, prefix, cipher = _split(blob)
    try:
        return AESGCM(_key(passphrase, header.raw["kdf"])).decrypt(
            base64.b64decode(header.raw["nonce"]), cipher, prefix
        )
    except InvalidTag:
        raise VaultPassphraseError("wrong passphrase (or the vault file is damaged).") from None


def read_header(path: Path) -> Header:
    with path.open("rb") as fh:
        start = fh.read(len(MAGIC) + _LEN_BYTES)
        if len(start) < len(MAGIC) + _LEN_BYTES or not start.startswith(MAGIC):
            raise VaultError("not a vault file.")
        length = int.from_bytes(start[len(MAGIC) :], "big")
        return read_header_bytes(start + fh.read(length))


def read_header_bytes(blob: bytes) -> Header:
    return _split(blob, need_cipher=False)[0]


def _split(blob: bytes, need_cipher: bool = True) -> tuple[Header, bytes, bytes]:
    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + _LEN_BYTES:
        raise VaultError("not a vault file.")
    length = int.from_bytes(blob[len(MAGIC) : len(MAGIC) + _LEN_BYTES], "big")
    end = len(MAGIC) + _LEN_BYTES + length
    if length > 4096 or len(blob) < end:
        raise VaultError("vault header is damaged.")
    try:
        raw = json.loads(blob[len(MAGIC) + _LEN_BYTES : end])
    except ValueError:
        raise VaultError("vault header is damaged.") from None
    header = _header(raw)
    cipher = blob[end:]
    if need_cipher and len(cipher) < 16:
        raise VaultError("vault file is cut short.")
    return header, blob[:end], cipher


def _header(raw: dict) -> Header:
    if not isinstance(raw, dict) or set(raw) != HEADER_KEYS:
        raise VaultError("vault header has unexpected fields.")
    if raw["format"] != FORMAT:
        raise VaultError(f"vault format {raw['format']} is not supported; update the app.")
    if raw["cipher"] != CIPHER:
        raise VaultError("vault cipher is not supported.")
    kdf = raw["kdf"]
    if not isinstance(kdf, dict) or set(kdf) != KDF_KEYS or kdf["name"] != "scrypt":
        raise VaultError("vault key settings are not supported.")
    return Header(vault_id=str(raw["vault_id"]), saved_at=_parse_time(raw["saved_at"]), raw=raw)


def check_vault_bytes(blob: bytes, *, strict_kdf: bool = True) -> str | None:
    """Why this content is not a properly encrypted vault, or None. Used by the pre-commit hook (brief 2a item 10)."""
    try:
        header, _, cipher = _split(blob)
    except VaultError as exc:
        return str(exc)
    if strict_kdf and header.raw["kdf"]["n"] < MIN_SCRYPT_N:
        return "vault key settings are too weak."
    for marker, what in ((b"SQLite format 3", "a database"), (b"PK\x03\x04", "a zip file")):
        if marker in cipher:
            return f"vault body contains {what} in the clear."
    if len(cipher) >= 4096 and _chi_square(cipher) > 400:
        return "vault body does not look encrypted."
    return None


def _chi_square(data: bytes) -> float:
    """Byte-frequency chi-square against uniform: about 255 for random bytes, thousands for anything structured."""
    expected = len(data) / 256
    counts = Counter(data)
    return sum((counts.get(b, 0) - expected) ** 2 / expected for b in range(256))


# ---- small helpers ------------------------------------------------------------------------------------------------


def _zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, data in members.items():
            zf.writestr(rel, data)
    return buf.getvalue()


def _unzip(plain: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(plain)) as zf:
        names = zf.namelist()
        if not set(names) <= set(MEMBERS):
            raise VaultError("vault holds unexpected files.")
        return {rel: zf.read(rel) for rel in names}


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _sha(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text)
