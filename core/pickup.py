"""Pick up exports from the downloads folder into the private inbox, only when they are clearly Deckhand exports.

A file is picked up only if all three hold:
1. it came from the Deckhand site: Windows' "Mark of the Web" note on the file (the Zone.Identifier stream that Edge
   and Chrome write) names that host as HostUrl, or as ReferrerUrl when HostUrl is blank or generic;
2. its content is one of the four exports (core.ingest.detect);
3. it is recent (MAX_AGE_DAYS) and sits directly in the folder (no subfolders).

Recognised exports with no source note are listed as "source unknown" and move only when ticked by hand. Exports from
another site are listed and left alone. Everything else is ignored and not listed. Nothing moves until asked.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

from core.config import SYNCED_FOLDER_MARKERS
from core.ingest.detect import SPREADSHEET, WEB_PAGE, detect_kind

MAX_AGE_DAYS = 30
READY, UNKNOWN_SOURCE, OTHER_SITE = "ready", "unknown_source", "other_site"


@dataclass(frozen=True)
class Found:
    path: Path
    kind: str
    status: str  # READY, UNKNOWN_SOURCE or OTHER_SITE
    modified: datetime

    @property
    def name(self) -> str:
        return self.path.name


def read_source(path: Path) -> tuple[str | None, str | None]:
    """(HostUrl, ReferrerUrl) from the file's Zone.Identifier stream, or (None, None) if it has none."""
    try:
        text = Path(f"{path}:Zone.Identifier").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, None
    values = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        values[key.strip().lower()] = value.strip()
    return values.get("hosturl") or None, values.get("referrerurl") or None


def _host(url: str | None) -> str | None:
    if not url:
        return None
    if url.lower().startswith("blob:"):  # exports built in the page: blob:https://site/...
        url = url[5:]
    host = urlparse(url).hostname
    return host.lower() if host else None


def source_status(path: Path, allowed_host: str) -> str:
    host_url, referrer = read_source(path)
    hosts = [h for h in (_host(host_url), _host(referrer)) if h]
    if not hosts:
        return UNKNOWN_SOURCE
    allowed = allowed_host.lower()
    if any(h == allowed or h.endswith("." + allowed) for h in hosts):
        return READY
    return OTHER_SITE


def is_synced(folder: Path) -> bool:
    return any(marker in str(folder).lower() for marker in SYNCED_FOLDER_MARKERS)


def scan(folder: Path, allowed_host: str, *, now: datetime | None = None) -> list[Found]:
    """Recognised exports in the folder, newest first. Opens only recent spreadsheets and web pages."""
    if not folder.is_dir():
        return []
    cutoff = (now or datetime.now()) - timedelta(days=MAX_AGE_DAYS)
    found = []
    for path in folder.iterdir():
        if not path.is_file() or path.suffix.lower() not in SPREADSHEET | WEB_PAGE:
            continue
        modified = datetime.fromtimestamp(path.stat().st_mtime)
        if modified < cutoff:
            continue
        kind = detect_kind(path)
        if kind:
            found.append(Found(path, kind, source_status(path, allowed_host), modified))
    return sorted(found, key=lambda f: f.modified, reverse=True)


def _free_name(target_dir: Path, name: str) -> Path:
    target = target_dir / name
    stem, suffix, n = target.stem, target.suffix, 2
    while target.exists():
        target = target_dir / f"{stem} ({n}){suffix}"
        n += 1
    return target


def move_to_inbox(
    folder: Path, names: list[str], inbox: Path, allowed_host: str, replace: set[str] | frozenset = frozenset()
) -> list[str]:
    """Move the named files (and a saved page's _files folder) into the inbox. Only names that a fresh scan still
    recognises, and that are not from another site, are moved. A name already in the inbox is replaced when it is in
    `replace`, otherwise the incoming file gets a number ("name (2).xlsx"). Returns the names moved."""
    allowed = {f.name: f for f in scan(folder, allowed_host) if f.status != OTHER_SITE}
    inbox.mkdir(parents=True, exist_ok=True)
    moved = []
    for name in names:
        item = allowed.get(name)
        if item is None:
            continue
        companion = item.path.with_name(item.path.stem + "_files")
        has_companion = item.kind == "groups" and companion.is_dir()
        if name in replace and (inbox / name).is_file():
            (inbox / name).unlink()
            if has_companion and (inbox / companion.name).is_dir():
                shutil.rmtree(inbox / companion.name)
        target = _free_name(inbox, item.name)
        shutil.move(str(item.path), str(target))
        if has_companion:
            shutil.move(str(companion), str(_free_name(inbox, target.stem + "_files")))
        moved.append(name)
    return moved


@dataclass(frozen=True)
class Clash:
    name: str
    inbox_modified: datetime
    incoming_modified: datetime

    @property
    def incoming_newer(self) -> bool:
        return self.incoming_modified > self.inbox_modified


@dataclass(frozen=True)
class MovePlan:
    moves: list[str]
    clashes: list[Clash]
    rest: list[str]  # other exports from the site in Downloads: sent to the Recycle Bin with the move

    @property
    def needs_confirming(self) -> bool:
        return bool(self.clashes or self.rest)


def plan_move(folder: Path, names: list[str], inbox: Path, allowed_host: str) -> MovePlan:
    """What "Move ticked, delete the rest" will do, before it does it."""
    found = [f for f in scan(folder, allowed_host) if f.status != OTHER_SITE]
    moves = [f for f in found if f.name in set(names)]
    clashes = [
        Clash(f.name, datetime.fromtimestamp((inbox / f.name).stat().st_mtime), f.modified)
        for f in moves
        if (inbox / f.name).is_file()
    ]
    rest = [f.name for f in found if f.name not in set(names)]
    return MovePlan([f.name for f in moves], clashes, rest)


def list_inbox(inbox: Path) -> list[Found]:
    """Files in the inbox, newest first. Exports are READY; anything else has kind None and status "not_export"."""
    if not inbox.is_dir():
        return []
    rows = []
    for path in inbox.iterdir():
        if path.is_file():
            kind = detect_kind(path)
            modified = datetime.fromtimestamp(path.stat().st_mtime)
            rows.append(Found(path, kind or "", READY if kind else "not_export", modified))
    return sorted(rows, key=lambda f: f.modified, reverse=True)


def clear_inbox(inbox: Path, names: list[str] | None = None, recycle=None) -> list[str]:
    """Send the named inbox files (all of them when names is None, folders too) to the Recycle Bin."""
    recycle = recycle or _recycle
    if not inbox.is_dir():
        return []
    items = [p for p in inbox.iterdir() if names is None or p.name in set(names)]
    if names is not None:  # a saved page's _files folder goes with its page
        items += [inbox / (Path(n).stem + "_files") for n in names if (inbox / (Path(n).stem + "_files")).is_dir()]
    if items:
        recycle(items)
    return sorted(p.name for p in items)


def preticked(found: list[Found]) -> set[str]:
    """Names ticked by default: the newest ready file of each kind, and every ready weekly schedule (one per week)."""
    ticked, seen = set(), set()
    for f in found:  # newest first
        if f.status != READY:
            continue
        if f.kind == "schedule" or f.kind not in seen:
            ticked.add(f.name)
        seen.add(f.kind)
    return ticked


def older(found: list[Found]) -> set[str]:
    """Names with a newer file of the same kind listed (weekly schedules excepted)."""
    out, seen = set(), set()
    for f in found:
        if f.kind != "schedule" and f.kind in seen:
            out.add(f.name)
        seen.add(f.kind)
    return out


def _recycle(paths: list[Path]) -> None:
    """Send to the Recycle Bin (Windows), so a slip can be undone."""
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]  # fmt: skip

    files = "".join(str(p.resolve()) + "\0" for p in paths) + "\0"
    op = SHFILEOPSTRUCTW(
        None, 3, files, None, 0x0040 | 0x0010 | 0x0400 | 0x0004
    )  # DELETE; UNDO|NOCONFIRM|NOERRORUI|SILENT
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) != 0:
        raise OSError("the files could not be sent to the Recycle Bin")


def delete_found(folder: Path, names: list[str], allowed_host: str, recycle=None) -> list[str]:
    """Send the named exports (and a saved page's _files folder) to the Recycle Bin. Like the move, only names a
    fresh scan still recognises are touched, and never files from another site. Returns the names deleted."""
    allowed = {f.name: f for f in scan(folder, allowed_host) if f.status != OTHER_SITE}
    targets, done = [], []
    for name in names:
        item = allowed.get(name)
        if item is None:
            continue
        targets.append(item.path)
        companion = item.path.with_name(item.path.stem + "_files")
        if item.kind == "groups" and companion.is_dir():
            targets.append(companion)
        done.append(name)
    if targets:
        (recycle or _recycle)(targets)
    return done
