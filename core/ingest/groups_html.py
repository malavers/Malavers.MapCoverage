"""Saturday groups: saved HTML page with a "Group N" label per group and the names under it (brief section 4).

Role tags: [Overseer], [Servant] and [Assistant] mark a group's leaders (decisions log 2026-12-09: a servant leads a
group that has no overseer); other tags are dropped. A tag in its own text item belongs to the name before it.
Real page (8 December 2026): each label is a bold span, not a heading (span.fw-bold < div.col < div.row <
div.container), five groups. So the parser does not rely on tag names: a group's block is the largest element around
its label that holds no other group's label, and its members are the text items after the label in that block.
Where the names sit inside the block is ASSUMED until inspect shows the block layout.
"""

from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

from core.ingest.common import FormatError

_GROUP = re.compile(r"^\s*Group\s+(\d+)\s*$", re.IGNORECASE)
_TAG = re.compile(r"\[[^\]]*\]")
LEADER_ROLES = ("overseer", "servant", "assistant")  # order: the first one a person has is their role
_SKIP = ("script", "style", "svg", "button", "noscript", "template")


def group_labels(soup: BeautifulSoup) -> list[tuple[int, Tag]]:
    """Each element whose own text is exactly 'Group N', in page order."""
    out = []
    for s in soup.find_all(string=_GROUP):
        if isinstance(s.parent, Tag) and s.parent.name not in _SKIP:
            out.append((int(_GROUP.match(s).group(1)), s.parent))
    return out


def group_block(label: Tag, labels: set[int]) -> Tag:
    """Climb from the label while the parent still holds only this one group label."""
    block = label
    while block.parent is not None and block.parent.name not in (None, "[document]", "body", "html"):
        inside = sum(1 for el in block.parent.find_all(True) if id(el) in labels)
        if inside > 1:
            break
        block = block.parent
    return block


def _role(tags: list[str]) -> str | None:
    found = {t.strip("[] ").lower() for t in tags}
    return next((r for r in LEADER_ROLES if r in found), None)


def block_people(block: Tag, label: Tag) -> list[tuple[Tag, str, str | None]]:
    """People after the label inside the block: (element holding the name, cleaned name, leader role or None)."""
    items: list[tuple[Tag, str, list[str]]] = []
    after = False
    for node in block.descendants:
        if node is label:
            after = True
            continue
        if not after or not isinstance(node, NavigableString) or type(node) is not NavigableString:
            continue
        parent = node.parent
        if parent is label or any(p.name in _SKIP for p in [parent, *parent.parents] if isinstance(p, Tag)):
            continue
        tags = _TAG.findall(str(node))
        cleaned = " ".join(_TAG.sub(" ", str(node)).split())
        if cleaned:
            items.append((parent, cleaned, tags))
        elif tags and items:  # a tag in its own element: it belongs to the name before it
            items[-1][2].extend(tags)
    return [(parent, name, _role(tags)) for parent, name, tags in items]


def block_items(block: Tag, label: Tag) -> list[tuple[Tag, str]]:
    """Text items after the label inside the block: (element holding the text, cleaned text)."""
    return [(parent, name) for parent, name, _ in block_people(block, label)]


def parse_group_roles(path: Path) -> dict[int, list[tuple[str, str | None]]]:
    """Each group's people in page order, with their leader role (overseer, servant, assistant) or None."""
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "lxml")
    labels = group_labels(soup)
    ids = {id(el) for _, el in labels}
    groups: dict[int, list[tuple[str, str | None]]] = {}
    for number, label in labels:
        block = group_block(label, ids)
        groups[number] = [(name, role) for _, name, role in block_people(block, label)]
    if not groups:
        raise FormatError("groups page: no 'Group N' labels found")
    return groups


def parse_groups(path: Path) -> dict[int, list[str]]:
    return {g: [name for name, _ in people] for g, people in parse_group_roles(path).items()}
