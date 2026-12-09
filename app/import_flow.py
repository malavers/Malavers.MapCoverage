"""The Import page's stages and export table (decisions log, "Import page flow"). Name-free; no database access.

Stages: 1 Get exports (1.1 Open Deckhand and download, 1.2 Move to inbox), 2 Preview (runs by itself after the move),
3 Review (3.1 Problems, 3.2 Names to match), 4 Import, 5 Save to vault. Each stage is done, now, waiting or skip.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

NUDGE_DAYS = 30  # an export last imported longer ago than this gets "worth a fresh one"

# kind -> (when it is needed, needed every import?)
NEEDED = {
    "history": ("every import", True),
    "status": ("every import", True),
    "groups": ("when groups change", False),
    "schedule": ("when a new week is out", False),
}


@dataclass(frozen=True)
class Stage:
    no: int
    anchor: str
    label: str
    note: str
    state: str  # done, now, waiting, skip


@dataclass(frozen=True)
class ExportRow:
    kind: str
    label: str
    when: str
    every_import: bool
    last_imported: date | None
    in_inbox: str | None  # newest inbox file of this kind
    nudge: bool  # last imported over NUDGE_DAYS ago


def export_rows(labels: dict, last: dict[str, date | None], inbox: list, today: date) -> list[ExportRow]:
    """inbox: pickup.Found rows, newest first."""
    rows = []
    for kind, (when, every) in NEEDED.items():
        newest = next((f.name for f in inbox if f.kind == kind), None)
        as_of = last.get(kind)
        nudge = as_of is not None and (today - as_of).days > NUDGE_DAYS
        rows.append(ExportRow(kind, labels[kind], when, every, as_of, newest, nudge))
    return rows


def stages(*, inbox_count: int, preview, review_items: int) -> list[Stage]:
    applied = bool(preview and preview.applied)
    previewed = preview is not None and not applied

    def state(done: bool, now: bool) -> str:
        return "done" if done else "now" if now else "waiting"

    review_note = f"{review_items} to look at" if review_items else "nothing to review"
    if applied or (previewed and not review_items):
        review = Stage(3, "stage-3", "Review", review_note, "skip" if not review_items else "done")
    else:
        review = Stage(3, "stage-3", "Review", review_note if previewed else "if problems", state(False, previewed))
    return [
        Stage(1, "stage-1", "Get exports", "every import", state(inbox_count > 0 or preview is not None, True)),
        Stage(2, "stage-2", "Preview", "automatic", state(preview is not None, inbox_count > 0)),
        review,
        Stage(4, "stage-4", "Import", "one click", state(applied, previewed and not review_items)),
        Stage(5, "stage-5", "Save to vault", "after import", state(False, applied)),
    ]
