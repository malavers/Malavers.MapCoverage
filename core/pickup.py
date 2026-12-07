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


def move_to_inbox(folder: Path, names: list[str], inbox: Path, allowed_host: str) -> list[str]:
    """Move the named files (and a saved page's _files folder) into the inbox. Only names that a fresh scan still
    recognises, and that are not from another site, are moved. Returns the names moved."""
    allowed = {f.name: f for f in scan(folder, allowed_host) if f.status != OTHER_SITE}
    inbox.mkdir(parents=True, exist_ok=True)
    moved = []
    for name in names:
        item = allowed.get(name)
        if item is None:
            continue
        shutil.move(str(item.path), str(_free_name(inbox, item.name)))
        companion = item.path.with_name(item.path.stem + "_files")
        if item.kind == "groups" and companion.is_dir():
            shutil.move(str(companion), str(_free_name(inbox, companion.name)))
        moved.append(name)
    return moved
