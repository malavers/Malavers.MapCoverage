"""Possible typos in map names, flagged in Review with a proposed edit (Michael, 9 December 2026).

Nothing is remembered or changed here: Michael fixes the name in Deckhand and the next import brings it in. Two
checks, both explainable: a street abbreviation written unusually ("ST." -> "St."), and a word close to a word at least
as common in other map names ("Miggle" next to "Middle"; equally common: both maps are flagged and Michael picks). A
misspelt word with no look-alike is not caught.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

_WORD = re.compile(r"[A-Za-z]+")
_ABBREV = re.compile(r"\b([A-Za-z]{2,4})\.")
STREET_TYPES = {"st", "rd", "dr", "cr", "ct", "cct", "ave", "pl", "pde", "tce", "hwy", "cl", "ln", "gr", "esp", "bvd"}


@dataclass(frozen=True)
class NameFlag:
    map_number: str
    name: str
    proposed: str
    reason: str


def _distance(a: str, b: str) -> int:
    """Letters changed, added or removed to turn one word into the other (case ignored)."""
    a, b = a.lower(), b.lower()
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def _looks_like(a: str, b: str) -> bool:
    """Close but not the same: one letter apart, or two for words of 6+ letters."""
    if a.lower() == b.lower():
        return False
    return _distance(a, b) <= (2 if min(len(a), len(b)) >= 6 else 1)


def flag_map_names(names: dict[str, str]) -> list[NameFlag]:
    """names: map_number -> map name. One flag per map, with every proposed edit applied."""
    counts = Counter(w for name in names.values() for w in set(_WORD.findall(name)))
    flags = []
    for number, name in sorted(names.items()):
        proposed, reasons = name, []
        for m in _ABBREV.finditer(name):
            word = m.group(1)
            if word.lower() in STREET_TYPES and word != word.capitalize():
                proposed = proposed.replace(m.group(0), word.capitalize() + ".")
                reasons.append(f'"{word}." written unusually')
        for word in sorted(set(_WORD.findall(name))):
            if len(word) < 5:
                continue
            look = sorted((w for w in counts if counts[w] >= counts[word] and _looks_like(word, w)), key=counts.get)
            if not look:
                continue
            other = look[-1]
            proposed = re.sub(rf"\b{re.escape(word)}\b", other, proposed)
            if counts[other] > counts[word]:
                reasons.append(f'"{word}" looks like "{other}" (in {counts[other]} other map names)')
            else:
                reasons.append(f'"{word}" looks like "{other}" (as common): one of them may be misspelt')
        if proposed != name:
            flags.append(NameFlag(number, name, proposed, "; ".join(reasons)))
    return flags


def folder_name_flags(folder, use: list[str] | None = None) -> list[NameFlag] | None:
    """Flags for the map names in the newest status export (and history maps the status does not list).
    None: no status or history among the files, so no map names were seen."""
    from core.ingest.common import FormatError
    from core.ingest.history import parse_history
    from core.ingest.history_checks import newest_exports
    from core.ingest.status import parse_status

    files = newest_exports(folder, use)
    if "history" not in files and "status" not in files:
        return None
    names: dict[str, str] = {}
    try:
        if "history" in files:
            names.update(
                {r.map_number: r.map_name for r in sorted(parse_history(files["history"]), key=lambda r: r.check_out)}
            )
        if "status" in files:
            names.update({r.map_number: r.map_name for r in parse_status(files["status"]).rows if r.in_coverage})
    except FormatError:
        return None
    return flag_map_names(names)
