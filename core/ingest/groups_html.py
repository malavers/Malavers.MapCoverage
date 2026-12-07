"""Saturday groups: saved HTML page with "Group N" headings and the names under them (brief section 4).

Role tags such as [Servant] are dropped. The real page markup is not known yet (assumed); check with inspect.
"""

from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup

from core.ingest.common import FormatError

_GROUP = re.compile(r"^\s*Group\s+(\d+)\s*$", re.IGNORECASE)
_TAG = re.compile(r"\[[^\]]*\]")
_HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]


def parse_groups(path: Path) -> dict[int, list[str]]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "lxml")
    groups: dict[int, list[str]] = {}
    for heading in soup.find_all(_HEADINGS):
        match = _GROUP.match(heading.get_text())
        if not match:
            continue
        members: list[str] = []
        for node in heading.find_all_next(["li", *_HEADINGS]):
            if node.name in _HEADINGS:
                break
            name = " ".join(_TAG.sub(" ", node.get_text()).split())
            if name:
                members.append(name)
        groups[int(match.group(1))] = members
    if not groups:
        raise FormatError("groups page: no 'Group N' headings found")
    return groups
