"""Which groups a check-out counts for (decisions log 2026-12-09): the groups its person led while the map was held."""

from datetime import date
from pathlib import Path

from core.db import open_coverage
from core.ingest.pipeline import _derive_group_credit

RELIABLE = date(2026, 6, 1)


def test_group_credit_rules(tmp_path: Path):
    conn = open_coverage(tmp_path / "coverage.db")
    conn.execute("INSERT INTO maps (map_number, map_name, in_coverage) VALUES ('1', 'City - Test 1', 1)")
    conn.executemany("INSERT INTO publishers (publisher_id) VALUES (?)", [(f"P{n}",) for n in range(1, 7)])
    conn.executemany(
        "INSERT INTO day_leaders (service_day, publisher_id, valid_from, valid_to) VALUES (?, ?, ?, ?)",
        [
            ("Tue", "P1", "2026-11-01", "2026-11-30"),  # P1 leads Tuesday in November only
            ("Fri", "P2", "2026-11-01", None),  # P2 leads Friday and is Group 2's assistant
            ("Sun", "P4", "2026-11-15", "2026-11-15"),  # P4 leads one Sunday
        ],
    )
    conn.executemany(
        "INSERT INTO group_membership (publisher_id, group_no, valid_from, valid_to, basis, group_role) "
        "VALUES (?, ?, ?, ?, 'confirmed', ?)",
        [
            ("P2", 2, "2026-12-01", None, "assistant"),  # first page 1 Dec: reaches back to RELIABLE
            ("P3", 3, "2026-12-01", None, "servant"),
            ("P5", 1, "2026-12-01", None, None),  # an ordinary member
            ("P6", 4, "2026-12-01", "2026-12-14", "overseer"),  # overseer until 14 Dec, then a member
            ("P6", 4, "2026-12-15", None, None),
        ],
    )
    rows = [  # (publisher, check_out, check_in, expected led_groups, credit, service_day)
        ("P1", "2026-11-10", "2026-11-20", "TUE", "one", "Tue"),
        ("P1", "2026-12-08", None, None, "non_leader", None),  # no longer leads anything
        ("P2", "2026-11-10", None, "FRI,SAT-2", "shared", None),  # leads two groups: shared, both named
        ("P3", "2026-10-01", "2026-10-20", "SAT-3", "one", "Sat"),  # before the first page, after RELIABLE
        ("P4", "2026-11-10", "2026-11-20", "SUN", "one", "Sun"),  # held over the Sunday they led
        ("P4", "2026-11-01", "2026-11-08", None, "non_leader", None),  # returned before it
        ("P5", "2026-12-08", None, None, "non_leader", None),
        ("P6", "2026-12-10", "2026-12-30", "SAT-4", "one", "Sat"),  # overseer when checked out
        ("P6", "2026-12-20", None, None, "non_leader", None),
        ("P3", "2026-05-01", "2026-05-10", None, "unknown", None),  # before group records
        (None, "2026-11-10", None, None, "unknown", None),  # no person on the row
    ]
    conn.executemany(
        "INSERT INTO assignments (map_number, publisher_id, check_out, check_in, status) VALUES ('1', ?, ?, ?, 'out')",
        [r[:3] for r in rows],
    )
    _derive_group_credit(conn, RELIABLE)
    got = [
        tuple(r)
        for r in conn.execute("SELECT led_groups, group_credit, service_day FROM assignments ORDER BY assignment_id")
    ]
    conn.close()
    assert got == [r[3:] for r in rows]
