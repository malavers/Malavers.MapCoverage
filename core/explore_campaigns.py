"""explore-campaigns: name-free evaluation of campaign check-outs in the map history, before building anything.

Exploration only (decisions log, 8 December 2026): Michael runs it on the private inbox and pastes the output. People
appear only as counts; map numbers and names print; the inspect guard masks any person word that slips through.
Durations and people per campaign are left out on purpose (decisions log).
"""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from core.ingest.history import HistoryRow, parse_history
from core.ingest.history_checks import newest_exports
from core.ingest.status import NOT_IN_COVERAGE, parse_status
from core.inspector import Masker

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def periods(rows: list[HistoryRow], gap_days: int) -> list[list[HistoryRow]]:
    """Campaign check-outs grouped: a gap of more than gap_days between check-outs starts a new campaign."""
    out: list[list[HistoryRow]] = []
    for r in sorted((r for r in rows if r.campaign and r.check_out), key=lambda r: r.check_out):
        if out and (r.check_out - out[-1][-1].check_out).days <= gap_days:
            out[-1].append(r)
        else:
            out.append([r])
    return out


def area(name: str) -> str:
    head = name.split(":", 1)[0].strip()
    return head if ":" in name else "Other"


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else f"{n}/0"


def explore(rows: list[HistoryRow], coverage: dict[str, str], as_of: date, gap: int = 14) -> list[str]:
    rows = [r for r in rows if r.check_out and not r.date_problem]
    regular = [r for r in rows if not r.campaign]
    camp = [r for r in rows if r.campaign]
    maps = sorted(coverage)
    lines = [f"explore-campaigns: as of {as_of:%d/%m/%Y}, {len(maps)} maps in coverage", ""]

    # A. Overview
    lines.append("A. check-outs per year: regular / campaign")
    years = sorted({r.check_out.year for r in rows})
    for y in years:
        lines.append(
            f"  {y}: {sum(1 for r in regular if r.check_out.year == y)} / "
            f"{sum(1 for r in camp if r.check_out.year == y)}"
        )
    camp_days = [(r.check_in - r.check_out).days for r in camp if r.check_in and r.check_in >= r.check_out]
    reg_days = [(r.check_in - r.check_out).days for r in regular if r.check_in and r.check_in >= r.check_out]
    if camp_days and reg_days:
        lines.append(
            f"  median days out: regular {statistics.median(reg_days):.0f}, campaign {statistics.median(camp_days):.0f}"
        )
    lines.append("  check-out weekday, regular: " + ", ".join(f"{d} {n}" for d, n in _weekdays(regular)))
    lines.append("  check-out weekday, campaign: " + ", ".join(f"{d} {n}" for d, n in _weekdays(camp)))
    lines.append("")

    # B. Periods (campaigns last weeks, not months: Michael, 8 December 2026)
    lines.append("B. campaign periods found, by gap that starts a new campaign:")
    lines.append("  " + ", ".join(f"{g} days: {len(periods(rows, g))}" for g in (7, 10, 14, 21, 30)))
    found = periods(rows, gap)
    areas = Counter(area(coverage[m]) for m in maps)
    lines.append(
        f"  with {gap} days (start to last check-out, weeks, check-outs, maps reached, by area, "
        "regular check-outs then):"
    )
    for p in found:
        start, end = p[0].check_out, p[-1].check_out
        reached = {r.map_number for r in p} & set(maps)
        reg_then = sum(1 for r in regular if start <= r.check_out <= end)
        by_area = Counter(area(coverage[m]) for m in reached)
        few = "  <- few: check the Campaign tick" if len(p) <= 2 else ""
        lines.append(
            f"  {start:%b %Y}: {start:%d/%m/%Y} to {end:%d/%m/%Y}, {(end - start).days // 7 + 1} wk, "
            f"{len(p)} check-outs, "
            f"maps {_pct(len(reached), len(maps))}, "
            + " ".join(f"{a} {by_area[a]}/{n}" for a, n in sorted(areas.items()))
            + f", regular {reg_then}{few}"
        )
    lines.append("")

    # C. Per map
    per_map = {m: sum(1 for p in found if m in {r.map_number for r in p}) for m in maps}
    lines.append(f"C. campaigns reaching each map (of {len(found)} campaigns):")
    hist = Counter(per_map.values())
    lines.append("  maps by campaigns reached: " + ", ".join(f"{k}: {hist[k]}" for k in sorted(hist)))
    top = sorted(maps, key=lambda m: (-per_map[m], m))[:10]
    lines.append("  most reached: " + "; ".join(f"{m} {coverage[m]} ({per_map[m]})" for m in top))
    never = [m for m in maps if per_map[m] == 0]
    lines.append(f"  never reached ({len(never)}): " + ("; ".join(f"{m} {coverage[m]}" for m in never) or "none"))
    by_area: dict[str, list[int]] = defaultdict(list)
    for m in maps:
        by_area[area(coverage[m])].append(per_map[m])
    lines.append(
        "  average campaigns reached by area: "
        + ", ".join(f"{a} {statistics.mean(v):.1f} ({len(v)} maps)" for a, v in sorted(by_area.items()))
    )
    recent = found[-3:]
    if recent:
        missed = [m for m in maps if not any(m in {r.map_number for r in p} for p in recent)]
        lines.append(
            f"  missed by all of the last {len(recent)} campaigns ({len(missed)}): " + (", ".join(missed) or "none")
        )
    lines.append("")

    # D. Two values: with and without campaigns
    lines.append("D. coverage without / with campaign check-outs")
    last_reg = {m: max((r.check_out for r in regular if r.map_number == m), default=None) for m in maps}
    last_any = {m: max((r.check_out for r in rows if r.map_number == m), default=None) for m in maps}
    for months, days in ((4, 122), (6, 183), (12, 365), (24, 730)):
        cut = as_of - timedelta(days=days)
        a = sum(1 for m in maps if not last_reg[m] or last_reg[m] < cut)
        b = sum(1 for m in maps if not last_any[m] or last_any[m] < cut)
        lines.append(f"  not worked in {months} months: {a} without campaigns, {b} with")
    hidden = [
        m
        for m in maps
        if (not last_reg[m] or last_reg[m] < as_of - timedelta(days=365))
        and last_any[m]
        and last_any[m] >= as_of - timedelta(days=365)
    ]
    lines.append(
        f"  maps a campaign makes look worked in the last 12 months ({len(hidden)}): " + (", ".join(hidden) or "none")
    )
    year_ago = as_of - timedelta(days=365)
    reg12 = Counter(r.map_number for r in regular if r.check_out >= year_ago)
    all12 = Counter(r.map_number for r in rows if r.check_out >= year_ago)
    lines.append(
        f"  times worked in the last 12 months, median per map: "
        f"{statistics.median(reg12[m] for m in maps):.1f} without, "
        f"{statistics.median(all12[m] for m in maps):.1f} with; "
        f"total {sum(reg12[m] for m in maps)} / {sum(all12[m] for m in maps)}"
    )
    same = [m for m in maps if last_reg[m]]  # the same maps both ways (maps with only campaign check-outs left out)
    days_since = [(as_of - last_reg[m]).days for m in same]
    days_any = [(as_of - last_any[m]).days for m in same]
    if days_since and days_any:
        lines.append(
            f"  median days since last worked: {statistics.median(days_since):.0f} without, "
            f"{statistics.median(days_any):.0f} with"
        )
    lines.append("")

    # E. Does a campaign stand in for regular work?
    lines.append("E. does campaign work change regular work?")
    gaps_after, gaps_plain = [], []
    by_map_reg: dict[str, list[date]] = defaultdict(list)
    for r in regular:
        by_map_reg[r.map_number].append(r.check_out)
    for m, outs in by_map_reg.items():
        outs.sort()
        camp_outs = [r.check_out for r in camp if r.map_number == m]
        for a, b in zip(outs, outs[1:], strict=False):
            (gaps_after if any(a < c < b for c in camp_outs) else gaps_plain).append((b - a).days)
    if gaps_after and gaps_plain:
        lines.append(
            f"  days between regular workings: median {statistics.median(gaps_plain):.0f} with no campaign between "
            f"({len(gaps_plain)} gaps), {statistics.median(gaps_after):.0f} with a campaign between ({len(gaps_after)})"
        )
    order = sorted(maps, key=lambda m: per_map[m])
    half = len(order) // 2
    span_years = max(1.0, (as_of - min(r.check_out for r in rows)).days / 365.25)
    for label, group in (("least", order[:half]), ("most", order[half:])):
        reg_rate = sum(len(by_map_reg[m]) for m in group) / len(group) / span_years if group else 0
        lines.append(f"  half of maps {label} reached by campaigns: {reg_rate:.1f} regular workings per map per year")
    lent = 0
    for r in camp:
        if any(
            o.map_number == r.map_number
            and o.check_out <= r.check_out
            and (o.check_in is None or o.check_in > r.check_out)
            for o in regular
        ):
            lent += 1
    lines.append(f"  campaign check-outs made while a regular check-out of the map was open: {_pct(lent, len(camp))}")
    return lines


def _weekdays(rows: list[HistoryRow]) -> list[tuple[str, int]]:
    c = Counter(r.check_out.weekday() for r in rows)
    return [(DAYS[i], c[i]) for i in range(7)]


def run(folder: Path, gap: int = 14) -> str:
    files = newest_exports(folder)
    if "history" not in files:
        return "explore-campaigns: no map history found in the inbox."
    rows = parse_history(files["history"])
    status = parse_status(files["status"]) if "status" in files else None
    if status:
        coverage = {r.map_number: r.map_name for r in status.rows if r.in_coverage}
        as_of = status.generated_on
    else:
        coverage = {r.map_number: r.map_name for r in rows if r.map_number not in NOT_IN_COVERAGE}
        as_of = None
    as_of = as_of or max(r.check_out for r in rows if r.check_out)
    masker = Masker()
    for r in rows:
        masker.remember(r.publisher_name)
    text, hits = masker.guard("\n".join(explore(rows, coverage, as_of, gap)))
    if hits:
        text += f"\nNOTE: {hits} word(s) matching a person were masked as [masked] (some may be map or place names)."
    return text


def main(argv: list[str] | None = None) -> int:
    from core.config import load_config

    parser = argparse.ArgumentParser(prog="explore-campaigns", description="Name-free campaign evaluation.")
    parser.add_argument("folder", nargs="?", type=Path, help="folder with the exports (default: the private inbox)")
    parser.add_argument("--gap", type=int, default=14, help="days without a campaign check-out that end a campaign")
    args = parser.parse_args(argv)
    print(run(args.folder or load_config().inbox_dir, args.gap))
    return 0


if __name__ == "__main__":
    sys.exit(main())
