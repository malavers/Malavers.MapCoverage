"""The Import page's stages, export table and review (decisions log, "Import page flow" and "Import review
redesign"). Name-free; no database access.

Stages: 1 Get exports (1.1 Open Deckhand and download, 1.2 Move to inbox), 2 Review (2.1 What will change, 2.2 Yellow,
2.3 Red, 2.4 Names to match), 3 Import, 4 Save to vault. Each stage is done, now, waiting or skip.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from core.ingest.decisions import MAP_NAME_ACTIONS, actions_for, name_flag_key, problem_key
from core.ingest.history_checks import RED, YELLOW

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


def stages(*, inbox_count: int, preview) -> list[Stage]:
    applied = bool(preview and preview.applied)
    previewing = preview is not None and not applied

    def state(done: bool, now: bool) -> str:
        return "done" if done else "now" if now else "waiting"

    return [
        Stage(1, "stage-1", "Get exports", "every import", state(inbox_count > 0 or preview is not None, True)),
        Stage(2, "stage-2", "Review", "decide each card", state(applied, previewing or inbox_count > 0)),
        Stage(3, "stage-3", "Import", "after review", state(applied, False)),
        Stage(4, "stage-4", "Save to vault", "after import", state(False, applied)),
    ]


# ---- review: yellow and red rows ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class ReviewRow:
    index: int  # position in the problem list: the form field suffix (the same files give the same list)
    problem: object
    key: str
    actions: list[tuple[str, str]]
    decision: str | None  # remembered from an earlier import, or None (new)


@dataclass
class Review:
    yellow_new: list[ReviewRow] = field(default_factory=list)
    yellow_done: list[ReviewRow] = field(default_factory=list)
    red_new: list[ReviewRow] = field(default_factory=list)
    red_done: list[ReviewRow] = field(default_factory=list)
    names_new: list[ReviewRow] = field(default_factory=list)  # 2.5 possible map-name typos (a NameFlag)
    names_done: list[ReviewRow] = field(default_factory=list)


def review(problems: list | None, remembered: dict[str, str], flags: list | None = None) -> Review:
    out = Review()
    for i, f in enumerate(flags or []):
        key = name_flag_key(f)
        row = ReviewRow(i, f, key, MAP_NAME_ACTIONS, remembered.get(key))
        (out.names_done if row.decision else out.names_new).append(row)
    for i, p in enumerate(problems or []):
        key = problem_key(p)
        row = ReviewRow(i, p, key, actions_for(p), remembered.get(key))
        red = p.severity == RED
        if row.decision:
            (out.red_done if red else out.yellow_done).append(row)
        else:
            (out.red_new if red else out.yellow_new).append(row)
    return out


def decide(
    problems: list | None, remembered: dict[str, str], form, flags: list | None = None
) -> tuple[dict[str, str], list[str]]:
    """The decisions the Review form makes, and what is still open (name-free sentences).

    form: y_mode / r_mode = all | select; tick_<i> = row ticked; act_<i> = the action chosen for row i (ticked new
    yellow rows, and any row decided earlier, which can be changed).
    """
    rv = review(problems, remembered, flags)
    decisions: dict[str, str] = {}
    open_items: list[str] = []
    names_left = 0
    for row in rv.names_new + rv.names_done:  # mn_<i>: the choice for map-name flag i
        choice = form.get(f"mn_{row.index}")
        if choice in {a for a, _ in row.actions}:
            if choice != row.decision:
                decisions[row.key] = choice
        elif not row.decision:
            names_left += 1
    if names_left:
        open_items.append(f"Map names (2.5): {names_left} still to choose")
    for row in rv.yellow_done + rv.red_done:
        choice = form.get(f"act_{row.index}")
        if choice in {a for a, _ in row.actions} and choice != row.decision:
            decisions[row.key] = choice
    y_mode, r_mode = form.get("y_mode"), form.get("r_mode")
    if rv.yellow_new:
        if y_mode not in ("all", "select"):
            open_items.append("Yellow (2.2): accept all assumptions, or select to change")
        for row in rv.yellow_new:
            choice = form.get(f"act_{row.index}") if y_mode == "select" and form.get(f"tick_{row.index}") else None
            if y_mode in ("all", "select"):
                decisions[row.key] = choice if choice in {a for a, _ in row.actions} else "accept"
    if rv.red_new:
        if r_mode == "all":
            decisions.update({row.key: "exclude" for row in rv.red_new})
        elif r_mode == "select":
            ticked = [row for row in rv.red_new if form.get(f"tick_{row.index}")]
            decisions.update({row.key: "exclude" for row in ticked})
            if len(ticked) < len(rv.red_new):
                open_items.append("Red (2.3): exclude every red row, or fix the rest in Deckhand and export again")
        else:
            open_items.append("Red (2.3): exclude all, or select to exclude")
    return decisions, open_items


__all__ = ["RED", "YELLOW", "Review", "ReviewRow", "decide", "export_rows", "review", "stages"]
