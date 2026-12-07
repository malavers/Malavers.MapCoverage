"""make-demo: build a fresh, name-free coverage.db from synthetic data (brief 2a item 7).

Names never enter this path: people become fake IDs starting with "D" (real IDs start with "P"), and core.identity
is not used. Derived fields follow the brief's rules in a simple form; once the Phase 1 importer exists, make-demo
should run the synthetic exports through the real import instead.
"""

from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from core.config import load_config
from core.db import open_coverage
from core.demo.world import DISTANCE_ORDER, World, build_world

_ID_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


class DemoError(RuntimeError):
    pass


def default_demo_path(data_dir: Path) -> Path:
    return data_dir / "demo" / "coverage.db"


def _demo_ids(world: World) -> dict[int, str]:
    rng = random.Random(f"demo-ids-{world.seed}")
    ids: dict[int, str] = {}
    for p in world.people:
        while (candidate := "D" + "".join(rng.choice(_ID_ALPHABET) for _ in range(6))) in ids.values():
            pass
        ids[p.key] = candidate
    return ids


def _fill(conn: sqlite3.Connection, world: World) -> None:
    ids = _demo_ids(world)
    reliable = world.reliable_from.isoformat()
    cur = conn.execute(
        "INSERT INTO data_loads (source_type, source_file, data_as_of, loaded_at, rows_in, rows_changed) "
        "VALUES ('demo', ?, ?, ?, ?, ?)",
        (
            f"synthetic seed {world.seed}",
            world.as_of.isoformat(),
            datetime.now(UTC).isoformat(timespec="seconds"),
            len(world.history),
            len(world.history),
        ),
    )
    load_id = cur.lastrowid

    for m in world.maps:
        band = DISTANCE_ORDER.index(m.locality_type) + 1 if m.locality_type else None
        conn.execute(
            "INSERT INTO maps (map_number, map_type, locality_type, place, map_name, distance_band, "
            "distance_band_source, in_coverage) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                m.number,
                m.map_type,
                m.locality_type,
                m.place,
                m.name,
                band,
                "assumed" if band else "unknown",
                int(m.in_coverage),
            ),
        )

    seen: dict[int, list[str]] = {}
    for row in world.history:
        seen.setdefault(row.person_key, []).append(row.check_out.isoformat())
    for key, dates in seen.items():
        conn.execute("INSERT INTO publishers VALUES (?, ?, ?)", (ids[key], min(dates), max(dates)))

    for row in world.history:
        person = world.person(row.person_key)
        if row.check_in is None:
            status, days_out = "out", None
        elif row.check_in < row.check_out:
            status, days_out = "needs_review", None
        else:
            status, days_out = "returned", (row.check_in - row.check_out).days
        inside = row.check_out >= world.reliable_from and not person.former
        group_no = person.group_no if inside else None
        kind = "group" if group_no else "unknown"
        if not inside:
            service_day = None
        elif person.leads:
            service_day = person.leads
        elif group_no:
            service_day = "Sat"
        elif person.sunday_rota:
            service_day = "Sun"
        else:
            service_day = None
        conn.execute(
            "INSERT INTO assignments (map_number, publisher_id, check_out, check_in, days_out, status, campaign_flag, "
            "assignment_kind, group_no, group_basis, service_day, lead_basis, data_flag, load_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unknown', ?, ?)",
            (
                row.map_number,
                ids[row.person_key],
                row.check_out.isoformat(),
                row.check_in.isoformat() if row.check_in else None,
                days_out,
                status,
                int(row.campaign),
                kind,
                group_no,
                "assumed" if group_no else "unknown",
                service_day,
                "check_in_before_check_out" if status == "needs_review" else None,
                load_id,
            ),
        )

    for p in world.people:
        if p.group_no and p.key in seen:
            conn.execute(
                "INSERT INTO group_membership (publisher_id, group_no, valid_from, basis, load_id) "
                "VALUES (?, ?, ?, 'assumed', ?)",
                (ids[p.key], p.group_no, reliable, load_id),
            )

    def leader_id(key: int | None) -> str | None:
        return ids[key] if key is not None and key in seen else None

    for day, key in world.leaders.items():  # weekdays carry forward until changed
        if day != "Sun":
            conn.execute(
                "INSERT INTO day_leaders (service_day, publisher_id, valid_from, load_id) VALUES (?, ?, ?, ?)",
                (day, leader_id(key), reliable, load_id),
            )
    sunday = world.reliable_from + timedelta(days=(6 - world.reliable_from.weekday()) % 7)
    while sunday <= world.as_of + timedelta(days=6):  # Sunday rotates weekly: one dated row per Sunday
        conn.execute(
            "INSERT INTO day_leaders (service_day, publisher_id, valid_from, valid_to, load_id) "
            "VALUES ('Sun', ?, ?, ?, ?)",
            (leader_id(world.sunday_leader(sunday)), sunday.isoformat(), sunday.isoformat(), load_id),
        )
        sunday += timedelta(days=7)
    for group_no in world.group_numbers:
        conn.execute(
            "INSERT INTO group_labels (group_key, label, short_label, sort_order, valid_from) VALUES (?, ?, ?, ?, ?)",
            (f"SAT-{group_no}", f"Saturday Group {group_no}", f"Sat G{group_no}", 30 + group_no, reliable),
        )


def make_demo(
    target: Path,
    *,
    real_coverage: Path | None = None,
    identity_dir: Path | None = None,
    seed: int = 7,
    force: bool = False,
) -> Path:
    """Build a demo coverage.db at target. Never the real coverage.db; never overwrites unless force."""
    if real_coverage is not None and target.resolve() == real_coverage.resolve():
        raise DemoError("make-demo will not write to the real coverage.db.")
    if target.exists():
        if not force:
            raise DemoError(f"{target} exists; pass --force to replace it.")
        for suffix in ("", "-journal", "-wal", "-shm"):
            Path(f"{target}{suffix}").unlink(missing_ok=True)
    world = build_world(seed=seed)
    conn = open_coverage(target, identity_dir)
    try:
        with conn:
            _fill(conn, world)
    finally:
        conn.close()
    return target


def main(argv: list[str] | None = None) -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(prog="make-demo", description="Build a synthetic, name-free coverage.db.")
    parser.add_argument("--out", type=Path, default=default_demo_path(cfg.data_dir))
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--force", action="store_true", help="replace an existing demo file")
    args = parser.parse_args(argv)
    try:
        path = make_demo(
            args.out, real_coverage=cfg.coverage_db, identity_dir=cfg.identity_dir, seed=args.seed, force=args.force
        )
    except DemoError as exc:
        print(f"make-demo: {exc}")
        return 1
    # Brief 2a: check-leaks runs before a demo export is produced. A leak deletes the file.
    from core.check_leaks import check, report

    result, source = check([path])
    if report(result, source) != 0:
        for suffix in ("", "-journal", "-wal", "-shm"):
            Path(f"{path}{suffix}").unlink(missing_ok=True)
        print("make-demo: leak check failed, demo file deleted.")
        return 1
    print(f"make-demo: wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
