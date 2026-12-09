"""inspect: a name-free summary of the raw exports, safe to paste into chat (brief 4a step 3).

Prints sheet names, headings, column types, row counts, date ranges, data-check counts and a few sample rows with
every person masked (Name-A, Name-B, ...). It never prints a real name:

- Columns that hold people (Publisher, Assigned, Conductor; the names on the groups page) are only counted and
  described by shape (words, letters, brackets), never printed.
- Columns that hold map data (number, map name, type, in/out, day, time, campaign) print their values.
- Title and footer rows, unknown sheets and free text are printed as shapes (`text(2 words, 13 chars)`) unless they
  match a known pattern ("Report Generated: <date>") or use only a few known words ("Map History").
- Before anything is printed, every person value and each of its words (5+ letters) is searched for in the output
  and masked if found, with a note. Role words (Overseer, Servant, Assistant, ...) and words that appear in map names
  are not masked on their own (Michael, 9 December 2026): they are not people. A whole person value still is.

Unmatched-name counts need identity.db, which this command does not open; they come with the import screen.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from bs4 import BeautifulSoup
from openpyxl import load_workbook

from core.ingest import groups_html, history, history_checks, schedule, status
from core.ingest.common import FormatError, parse_dmy

PERSON_COLUMNS = {"Publisher", "Assigned", "Conductor"}
MAP_NAME_COLUMNS = {"Name", "Map Name"}  # history and status: map names, printed
VALUE_COLUMNS = {
    "history": {"Number", "Name", "Campaign"},  # Name is the map name in this export
    "status": {"Map No.", "Map Type", "Map Name", "Count", "In", "Out"},
    "schedule": {"Day", "Time"},
}
ALL_VALUES = {"Map Name", "Name"}  # print every distinct value (map-name wording is still unknown)
DATE_COLUMNS = {"Check-out", "Check-in", "CheckOut", "CheckIn", "Date"}
KNOWN_HEADINGS = set(history.HEADINGS) | set(status.HEADINGS) | set(schedule.HEADINGS)
SAFE_WORDS = {
    "map", "maps", "history", "report", "reports", "schedule", "groups", "group", "export", "generated", "territory",
    "territories", "service", "field", "week", "weekly", "meeting", "meetings", "for", "of", "the", "and", "status",
    "am", "pm", "page", "total", "list", "assignments", "publisher", "publishers",
}  # fmt: skip
_GENERATED = re.compile(r"^Report Generated:\s*\d{1,2}/\d{1,2}/\d{4}(\s+\d{1,2}:\d{2}(:\d{2})?(\s*[AP]M)?)?\s*$", re.I)
_DMY_TEXT = re.compile(r"^\s*\d{1,2}/\d{1,2}/\d{4}")
_BRACKET = re.compile(r"\[[^\]]{1,30}\]")
SAMPLE_ROWS = 3
MAX_VALUES = 15


def person_shape(value: object) -> str:
    """Coarser than shape(): word count and punctuation only (what name matching needs), no lengths."""
    s = str(value).strip()
    words = s.split()
    extra = [
        label
        for mark, label in (
            (",", "comma"),
            ("(", "brackets"),
            ("[", "brackets"),
            (".", "full stop"),
            ("-", "hyphen"),
            ("'", "apostrophe"),
        )
        if mark in s
    ]
    if any(c.isdigit() for c in s):
        extra.append("digits")
    if s.isupper():
        extra.append("all capitals")
    tail = f", {', '.join(dict.fromkeys(extra))}" if extra else ""
    return f"{len(words)} word{'s' if len(words) != 1 else ''}{tail}"


def shape(value: object) -> str:
    """Describe a text without showing it."""
    s = str(value).strip()
    words = s.split()
    extra = []
    if any(c.isdigit() for c in s):
        extra.append("digits")
    if "," in s:
        extra.append("comma")
    if "(" in s or "[" in s:
        extra.append("brackets")
    tail = f", {', '.join(extra)}" if extra else ""
    return f"text({len(words)} word{'s' if len(words) != 1 else ''}, {len(s)} chars{tail})"


def safe_text(value: object) -> str:
    """A title/footer cell: shown only if it is a known pattern or uses only known words."""
    s = str(value).strip()
    if _GENERATED.match(s):
        return s
    words = re.findall(r"[A-Za-z]+", s)
    if words and all(w.lower() in SAFE_WORDS for w in words) and not any(c.isdigit() for c in s):
        return s
    return shape(s)


ROLE_WORDS = ("overseer", "servant", "assistant", "elder", "pioneer", "circuit")


@dataclass
class Masker:
    """Consistent stand-ins for people across the whole run, and the final guard."""

    labels: dict[str, str] = field(default_factory=dict)
    allowed: set[str] = field(default_factory=lambda: set(ROLE_WORDS))  # lower-case words never masked on their own

    def allow_words(self, value: object) -> None:
        self.allowed.update(w.lower() for w in re.findall(r"[^\W\d_]+", str(value)))

    def mask(self, value: object) -> str:
        s = " ".join(str(value).split())
        if not s:
            return "(blank)"
        if s not in self.labels:
            n = len(self.labels)
            letters = ""
            while True:
                letters = chr(65 + n % 26) + letters
                n = n // 26 - 1
                if n < 0:
                    break
            self.labels[s] = f"Name-{letters}"
        return self.labels[s]

    def remember(self, value: object) -> None:
        if str(value).strip():
            self.mask(value)

    def guard(self, text: str) -> tuple[str, int]:
        """Mask any person value, or any word of 5+ letters from one, that reached the output."""
        terms = set()
        for value in self.labels:
            terms.add(value)
            terms.update(w for w in re.findall(r"[^\W\d_]+", value) if len(w) >= 5 and w.lower() not in self.allowed)
        hits = 0
        for term in sorted(terms, key=len, reverse=True):
            pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
            text, n = pattern.subn("[masked]", text)
            hits += n
        return text, hits


# ---- spreadsheets -------------------------------------------------------------------------------------------------


def _kind(sheet_names: list[str], rows_by_sheet: dict[str, list[tuple]]) -> str:
    if "Map-History" in sheet_names:
        return "history"
    if "Maps" in sheet_names:
        return "status"
    for rows in rows_by_sheet.values():
        for row in rows[:10]:
            cells = {str(c).strip() for c in row if c is not None}
            if {"Day", "Conductor"} <= cells:
                return "schedule"
    return "unknown"


def _header_row(rows: list[tuple]) -> int | None:
    best, best_hits = None, 1
    for i, row in enumerate(rows[:10]):
        hits = sum(1 for c in row if c is not None and str(c).strip() in KNOWN_HEADINGS)
        if hits > best_hits:
            best, best_hits = i, hits
    return best


def _cell_kind(value: object) -> str:
    if value is None or (isinstance(value, str) and not value.strip()):
        return "blank"
    if isinstance(value, datetime | date):
        return "excel date"
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, int | float):
        return "number"
    if _DMY_TEXT.match(str(value)):
        return "d/m/yyyy text"
    return "text"


def _describe_column(heading: str, values: list[object], kind: str, masker: Masker) -> list[str]:
    kinds = Counter(_cell_kind(v) for v in values)
    kind_text = ", ".join(f"{k} {n}" for k, n in kinds.most_common())
    lines = [f"    {heading}: {kind_text}"]
    filled = [v for v in values if _cell_kind(v) != "blank"]
    if heading in MAP_NAME_COLUMNS:
        for v in filled:
            masker.allow_words(v)
    if heading in PERSON_COLUMNS:
        for v in filled:
            masker.remember(v)
        distinct = {" ".join(str(v).split()) for v in filled}
        shapes = Counter(person_shape(v) for v in distinct)
        lines.append(f"      people column: {len(distinct)} distinct, never printed. Shapes of the distinct values:")
        lines += [f"        {s}: {n}" for s, n in shapes.most_common(8)]
    elif heading in DATE_COLUMNS:
        dates = []
        for v in filled:
            try:
                d = parse_dmy(v)
            except FormatError:
                d = None
            if d:
                dates.append(d)
        if dates:
            lines.append(f"      range {min(dates):%d/%m/%Y} to {max(dates):%d/%m/%Y}")
        odd = [v for v in filled if _cell_kind(v) == "text"]
        if odd:
            lines.append(f"      not dates: {len(odd)} ({', '.join(sorted({shape(v) for v in odd})[:3])})")
    elif heading in VALUE_COLUMNS.get(kind, set()):
        counts = Counter(str(v).strip() for v in filled)
        limit = 200 if heading in ALL_VALUES else MAX_VALUES
        shown = sorted(counts)[:limit]
        more = f" (+{len(counts) - limit} more)" if len(counts) > limit else ""
        lines.append(f"      {len(counts)} distinct: " + "; ".join(shown) + more)
    else:
        distinct = {str(v).strip() for v in filled}
        if distinct:
            lines.append(
                f"      {len(distinct)} distinct, shown as shapes: "
                + "; ".join(sorted({shape(v) for v in distinct})[:4])
            )
    return lines


def _sample(row: tuple, headings: list[str], kind: str, masker: Masker) -> str:
    cells = []
    for heading, value in zip(headings, row, strict=False):
        if _cell_kind(value) == "blank":
            out = "-"
        elif heading in PERSON_COLUMNS:
            out = masker.mask(value)
        elif heading in DATE_COLUMNS or heading in VALUE_COLUMNS.get(kind, set()):
            out = value.strftime("%d/%m/%Y") if isinstance(value, datetime | date) else str(value).strip()
        else:
            out = shape(value) if isinstance(value, str) else str(value)
        cells.append(out)
    return " | ".join(cells)


def inspect_workbook(path: Path, masker: Masker) -> tuple[str, list[str]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        names = list(wb.sheetnames)
        rows_by_sheet = {n: [tuple(r) for r in wb[n].iter_rows(values_only=True)] for n in names}
    finally:
        wb.close()
    kind = _kind(names, rows_by_sheet)
    lines = [f"  workbook, looks like: {kind}", f"  sheets: {', '.join(names)}"]
    for name, rows in rows_by_sheet.items():
        width = max((len(r) for r in rows), default=0)
        lines.append(f"  sheet {name}: {len(rows)} rows x {width} columns")
        header = _header_row(rows)
        if header is None:
            filled = Counter(_cell_kind(c) for r in rows for c in r if _cell_kind(c) != "blank")
            lines.append(
                "    no expected headings; cells: " + (", ".join(f"{k} {n}" for k, n in filled.items()) or "none")
            )
            continue
        for i in range(header):
            cells = [safe_text(c) for c in rows[i] if _cell_kind(c) != "blank"]
            lines.append(f"    row {i + 1} (before the headings): {' | '.join(cells) or '(empty)'}")
        headings = [str(c).strip() if c is not None else "" for c in rows[header]]
        marked = [h if h in KNOWN_HEADINGS else f"{h or '(blank)'} [not expected]" for h in headings]
        lines.append(f"    headings on row {header + 1}: {' | '.join(marked)}")
        missing = [h for h in _expected(kind) if h not in headings]
        if missing:
            lines.append(f"    MISSING expected headings: {', '.join(missing)}")
        body = [r for r in rows[header + 1 :] if any(_cell_kind(c) != "blank" for c in r)]
        footer = [r for r in body if any(isinstance(c, str) and c.strip().startswith("Report Generated") for c in r)]
        data = [r for r in body if r not in footer]
        lines.append(f"    data rows: {len(data)}, footer rows: {len(footer)}")
        for r in footer:
            lines.append(f"    footer: {' | '.join(safe_text(c) for c in r if _cell_kind(c) != 'blank')}")
        for col, heading in enumerate(headings):
            if heading:
                values = [r[col] if col < len(r) else None for r in data]
                lines += _describe_column(heading, values, kind, masker)
        if data:
            lines.append(f"    sample rows (people masked): {' | '.join(headings)}")
            step = max(1, len(data) // SAMPLE_ROWS)
            for r in data[::step][:SAMPLE_ROWS]:
                lines.append(f"      {_sample(r, headings, kind, masker)}")
    return kind, lines


def _expected(kind: str) -> tuple[str, ...]:
    return {"history": history.HEADINGS, "status": status.HEADINGS, "schedule": schedule.HEADINGS}.get(kind, ())


# ---- the groups page ----------------------------------------------------------------------------------------------


def _path(node) -> str:
    parts = []
    for el in [node, *node.parents][:4]:
        if el.name in (None, "[document]"):
            break
        cls = ".".join(el.get("class", []) or [])
        parts.append(el.name + (f".{cls}" if cls else ""))
    return " < ".join(parts)


def inspect_html(path: Path, masker: Masker) -> tuple[str, list[str]]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "lxml")
    lines = ["  web page"]
    tags = Counter(el.name for el in soup.find_all(True))
    lines.append("  elements: " + ", ".join(f"{t} {n}" for t, n in tags.most_common(15)))
    group_nodes = [s for s in soup.find_all(string=re.compile(r"^\s*Group\s+\d+\s*$", re.I))]
    lines.append(f"  'Group N' texts found: {len(group_nodes)}")
    for s in group_nodes[:8]:
        lines.append(f"    {s.strip()} in {_path(s.parent)}")
    labels = groups_html.group_labels(soup)
    ids = {id(el) for _, el in labels}
    for number, label in labels[:8]:  # where the names sit: element paths and shapes only, never the text
        block = groups_html.group_block(label, ids)
        items = groups_html.block_items(block, label)
        lines.append(f"    Group {number} block: {_path(block)}; text items after the label: {len(items)}")
        by_path = Counter(_path(el) for el, _ in items)
        for where, n in by_path.most_common(6):
            shapes = Counter(person_shape(t) for el, t in items if _path(el) == where)
            lines.append(f"      {n} in {where}: " + "; ".join(f"{s} {c}" for s, c in shapes.most_common(4)))
    try:
        roles = groups_html.parse_group_roles(path)
        groups = {g: [n for n, _ in people] for g, people in roles.items()}
    except FormatError as exc:
        lines.append(f"  parser: FAILED: {exc}")
        return "groups", lines
    everyone = Counter()
    for members in groups.values():
        for m in members:
            masker.remember(m)
            everyone[m] += 1
    lines.append(f"  parser: {len(groups)} groups")
    for no, members in sorted(groups.items()):
        found = Counter(r for _, r in roles[no] if r)
        leaders = ", ".join(f"{r} {found[r]}" for r in groups_html.LEADER_ROLES if found[r]) or "no leaders"
        lines.append(f"    Group {no}: {len(members)} people; leaders: {leaders}")
    lines.append(
        f"  total {sum(everyone.values())}, distinct {len(everyone)}, "
        f"in more than one group {sum(1 for n in everyone.values() if n > 1)}"
    )
    shapes = Counter(person_shape(m) for m in everyone)
    lines.append("  shapes of the names: " + "; ".join(f"{s}: {n}" for s, n in shapes.most_common(6)))
    brackets = Counter(b for b in _BRACKET.findall(soup.get_text(" ")))
    if brackets:
        lines.append(
            "  bracket tags (dropped by the parser): " + ", ".join(f"{b} {n}" for b, n in brackets.most_common(10))
        )
    return "groups", lines


# ---- parser and data checks ---------------------------------------------------------------------------------------


def checks(kind: str, path: Path, found: dict) -> list[str]:
    try:
        if kind == "history":
            rows = history.parse_history(path)
            found["history"] = rows
            outs = [r.check_out for r in rows if r.check_out]
            dup = sum(
                n - 1 for n in Counter((r.map_number, r.publisher_name, r.check_out) for r in rows).values() if n > 1
            )
            years = Counter(d.year for d in outs)
            backwards = sum(1 for r in rows if r.check_in and r.check_out and r.check_in < r.check_out)
            return [
                f"  parser: {len(rows)} check-outs, {len({r.map_number for r in rows})} maps, "
                f"{len({r.publisher_name for r in rows if r.publisher_name})} distinct people",
                f"  checks: check-out range {min(outs):%d/%m/%Y} to {max(outs):%d/%m/%Y}"
                if outs
                else "  checks: no dates",
                f"    blank check-in {sum(1 for r in rows if r.check_out and not r.check_in)}, "
                f"check-in before check-out {backwards}, "
                f"unreadable dates {sum(1 for r in rows if r.date_problem)}, duplicates {dup}, "
                f"campaign rows {sum(1 for r in rows if r.campaign)}, "
                f"blank publisher {sum(1 for r in rows if not r.publisher_name)}",
                "    check-outs per year: " + ", ".join(f"{y} {n}" for y, n in sorted(years.items())),
            ]
        if kind == "status":
            export = status.parse_status(path)
            found["status"] = export
            rows = export.rows
            out = [r for r in rows if r.is_out]
            numbers = {r.map_number for r in rows}
            excluded = ", ".join(sorted(m for m in status.NOT_IN_COVERAGE if m in numbers))
            return [
                f"  parser: {len(rows)} maps ({sum(1 for r in rows if r.in_coverage)} in coverage), "
                f"generated {export.generated_on:%d/%m/%Y}"
                if export.generated_on
                else f"  parser: {len(rows)} maps, no generated date",
                f"  checks: out now {len(out)}, out with blank Assigned {sum(1 for r in out if not r.assigned_name)}, "
                f"in but Assigned filled {sum(1 for r in rows if not r.is_out and r.assigned_name)}, "
                f"out with no check-out date {sum(1 for r in out if not r.check_out)}, "
                f"excluded maps present: {excluded or 'none'}",
            ]
        if kind == "schedule":
            rows = schedule.parse_schedule(path)
            days = Counter(r.service_day for r in rows)
            dates = [r.on for r in rows]
            weeks = {d.isocalendar()[:2] for d in dates}
            return [
                f"  parser: {len(rows)} rows, days " + ", ".join(f"{d} {n}" for d, n in days.items()),
                f"  checks: dates {min(dates):%d/%m/%Y} to {max(dates):%d/%m/%Y}, weeks {len(weeks)}, "
                f"blank conductor {sum(1 for r in rows if not r.conductor_name)}"
                if dates
                else "  checks: no rows",
            ]
    except FormatError as exc:
        return [f"  parser: FAILED: {exc}"]
    return []


def _d(day: date | None) -> str:
    return f"{day:%d/%m/%Y}" if day else "blank"


def cross_checks(found: dict) -> list[str]:
    if "history" not in found or "status" not in found:
        return []
    latest = {}
    for r in found["history"]:
        if r.check_out and (r.map_number not in latest or r.check_out > latest[r.map_number]):
            latest[r.map_number] = r.check_out
    rows = found["status"].rows
    pending = sum(1 for r in rows if r.is_out and r.check_out and r.check_out > latest.get(r.map_number, date.min))
    not_in_history = sorted(r.map_number for r in rows if r.in_coverage and r.map_number not in latest)
    problems = history_checks.find_problems(found["history"], found["status"])
    kinds = Counter(p.kind for p in problems)
    red = sum(p.severity == history_checks.RED for p in problems)
    lines = [
        f"history problems: {len(problems)} "
        f"({red} red: not used until fixed; {len(problems) - red} yellow: used, assumed)"
    ]
    lines += [f"  {kind} {n}" for kind, n in kinds.most_common()]
    lines += [
        f"  {p.severity} {p.kind}: map {p.map_number}, row {p.row_no}, out {_d(p.check_out)}, in {_d(p.check_in)}"
        + (f", next row {p.next_row}{' (campaign)' if p.next_campaign else ''}" if p.next_row else "")
        for p in problems[:30]
    ]
    if len(problems) > 30:
        lines.append(f"  (+{len(problems) - 30} more on the Import screen)")
    return lines + [
        "history vs status:",
        f"  maps out with a check-out newer than the history (pending): {pending}",
        f"  status maps never in the history: {', '.join(not_in_history) or 'none'}",
    ]


def inspect_paths(paths: list[Path]) -> str:
    masker = Masker()
    found: dict = {}
    files = []
    for p in paths:
        files += sorted(f for f in p.iterdir() if f.is_file()) if p.is_dir() else [p]
    out = [f"inspect: {len(files)} file(s). People are masked; paste this into chat."]
    for f in files:
        out.append("")
        out.append(f"file {f.name} ({f.stat().st_size // 1024} KB)")
        suffix = f.suffix.lower()
        try:
            if suffix in {".xlsx", ".xlsm"}:
                kind, lines = inspect_workbook(f, masker)
            elif suffix in {".html", ".htm"}:
                kind, lines = inspect_html(f, masker)
            else:
                out.append("  not a spreadsheet or web page; skipped")
                continue
        except Exception as exc:  # noqa: BLE001 - report the kind of failure, never the content
            out.append(f"  could not read: {type(exc).__name__}")
            continue
        out += lines
        out += checks(kind, f, found)
    cross = cross_checks(found)
    if cross:
        out += ["", *cross]
    text, hits = masker.guard("\n".join(out))
    if hits:
        text += f"\nNOTE: {hits} word(s) matching a person were masked as [masked] (some may be map or place names)."
    return text


def main(argv: list[str] | None = None) -> int:
    from core.config import load_config

    parser = argparse.ArgumentParser(prog="inspect", description="Name-free summary of raw exports (brief 4a).")
    parser.add_argument("paths", nargs="*", type=Path, help="files or folders (default: the private inbox)")
    args = parser.parse_args(argv)
    if not args.paths:
        inbox = load_config().inbox_dir
        if not inbox.is_dir():
            inbox.mkdir(parents=True)
            print(f"inspect: created the inbox at {inbox}. Save the exports there and run inspect again.")
            return 0
    paths = args.paths or [inbox]
    missing = [p for p in paths if not p.exists()]
    if missing:
        print("inspect: not found: " + ", ".join(p.name for p in missing))
        return 1
    print(inspect_paths(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
