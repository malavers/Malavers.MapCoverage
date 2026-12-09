"""Names to match: unmatched history names and the choices made for them on the Import screen.

Allow-listed to import core.identity (pyproject TID251), so the app's routes never open identity.db themselves.
The rows returned carry names: they are for the Import screen on this laptop only, never logged or printed.
Choices are kept in identity.db and applied by the next map history import (a full snapshot), which gives the rows
their publisher_id, or marks a role title's check-outs with the role (core/roles.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core.identity import IDENTITY_FILE, IdentityError, open_identity
from core.roles import ROLES


@dataclass
class NamesToMatch:
    rows: list[dict] = field(default_factory=list)  # key, name, rows, first_seen, suggested (publisher_id or None)
    members: list[tuple[str, str]] = field(default_factory=list)  # (publisher_id, display name): merge targets
    moved: list[tuple[str, str]] = field(default_factory=list)  # people marked Moved, also merge targets
    roles: dict[str, str] = field(default_factory=lambda: dict(ROLES))


def names_to_match(identity_dir: Path, app_mode: str = "normal") -> NamesToMatch:
    """Open unmatched names with a suggested match. Empty in demo mode or before the first import."""
    if app_mode == "demo" or not (identity_dir / IDENTITY_FILE).is_file():
        return NamesToMatch()
    with open_identity(identity_dir, app_mode=app_mode) as store:
        rows = store.unmatched()
        for row in rows:
            row["suggested"] = store.suggest(row["name"])
        if not rows:
            return NamesToMatch()
        return NamesToMatch(rows, store.members(), store.members(moved=True))


def save_choices(identity_dir: Path, choices: dict[int, str], app_mode: str = "normal") -> tuple[int, list[str]]:
    """Save choices: {key: 'merge:<publisher_id>' | 'moved' | 'role:<code>'}; '' (Choose…) is skipped.

    Returns (saved, problems). A problem message never contains a name.
    """
    saved, problems = 0, []
    with open_identity(identity_dir, app_mode=app_mode) as store:
        for key, value in choices.items():
            if not value:
                continue
            try:
                kind, _, target = value.partition(":")
                if kind == "merge":
                    store.choose(key, "alias", target)
                elif kind == "moved":
                    store.choose(key, "moved")
                elif kind == "role":
                    store.choose(key, "role", target)
                else:
                    raise IdentityError("unknown choice.")
                saved += 1
            except IdentityError as exc:
                problems.append(f"Row {key}: {exc}")
    return saved, problems
