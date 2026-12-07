"""Leak scanner engine (brief 2a item 6). Pure: it is given the names to look for and never opens identity.db.

Findings carry a safe label (a publisher_id or "unmatched-N"), never the name itself, so the scanner's own output
cannot leak. Matching uses the same normalising as identity matching (case, accents, punctuation), on whole words.
"""

from __future__ import annotations

import html
import io
import re
import sqlite3
import zipfile
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from core.text import normalise_name

SQLITE_HEADER = b"SQLite format 3\x00"
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
_TAG = re.compile(r"<[^>]+>")
MIN_SINGLE_WORD = 6  # a one-word alias shorter than this would match ordinary words; counted as skipped


@dataclass(frozen=True)
class Finding:
    path: Path
    where: str
    label: str

    def describe(self) -> str:
        return f"{self.path}: known name ({self.label}) in {self.where}"


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    names_scanned: int = 0
    names_skipped: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.findings


class NameIndex:
    """Normalised names to look for, each with a safe label."""

    def __init__(self, names: Mapping[str, str]):
        self._labels: dict[str, str] = {}
        self.skipped = 0
        for name, label in names.items():
            norm = normalise_name(name)
            if not norm:
                continue
            if " " not in norm and len(norm) < MIN_SINGLE_WORD:
                self.skipped += 1
                continue
            for variant in _forms(name):  # hyphen as a space and hyphen dropped: lean towards catching
                self._labels.setdefault(variant, label)

    def __len__(self) -> int:
        return len(self._labels)

    def find(self, text: str) -> set[str]:
        if not text:
            return set()
        haystacks = [f" {form} " for form in _forms(text)]
        return {label for norm, label in self._labels.items() if any(f" {norm} " in h for h in haystacks)}


def _forms(text: str) -> set[str]:
    """Normalised text with hyphens read as spaces, and with hyphens dropped ("Fake-name" also as "Fakename")."""
    forms = {normalise_name(text)}
    if "-" in text:
        forms.add(normalise_name(text.replace("-", "")))
    return {f for f in forms if f}


def _strip_markup(text: str) -> str:
    return html.unescape(_TAG.sub(" ", text))


def _sqlite_texts(path: Path) -> Iterator[tuple[str, str]]:
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        for table in tables:
            cur = conn.execute(f'SELECT * FROM "{table}"')
            columns = [d[0] for d in cur.description]
            for row in cur:
                for column, value in zip(columns, row, strict=True):
                    if isinstance(value, str):
                        yield f"table {table}.{column}", value
                    elif isinstance(value, bytes):
                        yield f"table {table}.{column} (blob)", value.decode("utf-8", "ignore")
    finally:
        conn.close()


def _zip_texts(data: bytes) -> Iterator[tuple[str, str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            yield f"zip member {info.filename}", _strip_markup(zf.read(info).decode("utf-8", "ignore"))


def _pdf_texts(data: bytes) -> Iterator[tuple[str, str]]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    for number, page in enumerate(reader.pages, 1):
        yield f"PDF page {number}", page.extract_text() or ""


def texts_from_file(path: Path) -> Iterator[tuple[str, str]]:
    """Every piece of text a file could reveal: raw bytes in several encodings plus format-aware extraction."""
    data = path.read_bytes()
    yield "raw bytes (utf-8)", data.decode("utf-8", "ignore")
    yield "raw bytes (utf-16)", data.decode("utf-16-le", "ignore")
    yield "raw bytes (utf-16, offset)", data[1:].decode("utf-16-le", "ignore")
    yield "raw bytes (latin-1)", data.decode("latin-1")
    if data.startswith(SQLITE_HEADER):
        yield from _sqlite_texts(path)
    elif data.startswith(b"PK\x03\x04"):
        yield from _zip_texts(data)
    elif data.startswith(b"%PDF"):
        yield from _pdf_texts(data)
    if path.suffix.lower() in {".html", ".htm", ".xml", ".svg"} or b"<html" in data[:2048].lower():
        yield "markup text", _strip_markup(data.decode("utf-8", "ignore"))


def iter_files(paths: Iterable[Path]) -> Iterator[Path]:
    for path in paths:
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and not SKIP_DIRS.intersection(child.relative_to(path).parts):
                    yield child
        elif path.is_file():
            yield path
            for suffix in ("-wal", "-journal", "-shm"):  # SQLite side files can hold text the main file no longer does
                side = Path(f"{path}{suffix}")
                if side.is_file():
                    yield side


def scan(paths: Iterable[Path], names: Mapping[str, str], display_root: Path | None = None) -> ScanResult:
    index = NameIndex(names)
    result = ScanResult(names_scanned=len(index), names_skipped=index.skipped)
    for file in iter_files(paths):
        result.files_scanned += 1
        shown = file.relative_to(display_root) if display_root and file.is_relative_to(display_root) else file
        found: dict[str, str] = {}
        try:
            for where, text in texts_from_file(file):
                for label in index.find(text):
                    found.setdefault(label, where)
        except Exception as exc:  # report the file, not its contents
            result.errors.append(f"{shown}: could not fully read ({type(exc).__name__})")
        result.findings.extend(Finding(shown, where, label) for label, where in sorted(found.items()))
    return result
