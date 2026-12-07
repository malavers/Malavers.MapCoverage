"""A seeded synthetic world: maps, invented people, groups, leaders and check-out history.

Shapes follow brief section 4 (about 68 maps, 2020 to now, around 1,100 check-outs, 5 Saturday groups, weekday
leaders, former members who appear only in older history, spelling variants, a few data problems). Map numbering,
map-name wording and places are invented and labelled assumed until the real inspect output is seen.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

# Unmistakable invented names. The canary test asserts they never reach coverage.db, reports, logs or packs.
CANARY_NAMES = ("Zzyzx Testperson", "Quxley Fakename", "Vexmor Placeholder", "Wobbleton Madeup")

_FIRST = (
    "Arbo Blint Corvi Dabbet Elmo Fenwick Gorly Hesper Ibbot Jorvy Kestle Lumo Mirabel Nobbin Orrin Pellow Quenby "
    "Rusk Sabble Tobin Ulla Varrow Wendle Yarby Zinnia Brisk Caddow Drumble Embry Flinch Grue Hobb Imber Jessop"
).split()
_LAST = (
    "Fakely Testwood Dummer Mockridge Samplesby Notreal Placefield Stubbins Madeleyish Pretendle Fictory Inventon "
    "Boguswell Shambrook Fauxley Phantley Imitchell Makebelieve Counterfield Shamley Pseudall Unrealton"
).split()

LOCALITIES = (  # (locality_type, place, map count, number prefix): 68 maps in coverage
    ("City", "Northvale", 18, "C"),
    ("City", "Emberly", 10, "E"),
    ("SemiRural", "Fernhollow", 12, "S"),
    ("SemiRural", "Quarrow", 8, "Q"),
    ("Township", "Bramblecot", 10, "T"),
    ("Rural", "Dunmarsh", 10, "R"),
)
DISTANCE_ORDER = ("City", "SemiRural", "Township", "Rural")  # nearest first, assumed (brief section 8)
LEADER_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri")  # carry forward until changed
# Sunday's leader rotates weekly among a small rota (decisions log 2026-12-07), so it does not carry forward.
TYPO_PLACES = {"Fernhollow": "Fernholow", "Bramblecot": "Bramblecott"}  # like "Maplewoopd" in the real data


@dataclass(frozen=True)
class Person:
    key: int
    name: str
    group_no: int | None = None
    leads: str | None = None
    former: bool = False
    variant: str | None = None  # a second spelling that appears in some history rows
    sunday_rota: bool = False  # takes a turn leading on Sunday


@dataclass(frozen=True)
class MapDef:
    number: str
    map_type: str
    locality_type: str | None
    place: str | None
    name: str
    in_coverage: bool


@dataclass
class Checkout:
    map_number: str
    person_key: int
    check_out: date
    check_in: date | None
    campaign: bool = False
    written_name: str | None = None  # spelling as it appears in the export, if not the display name
    written_map_name: str | None = None  # map name as it appears in the export, if it has a typo


@dataclass
class World:
    seed: int
    as_of: date
    reliable_from: date
    maps: list[MapDef]
    people: list[Person]
    history: list[Checkout]
    pending: Checkout  # in the status export only: assigned after the history download
    leaders: dict[str, int | None] = field(default_factory=dict)  # this week's leader per day
    sunday_rota: list[int] = field(default_factory=list)

    def sunday_leader(self, sunday: date) -> int | None:
        """Who leads on a given Sunday: the rota takes turns week by week."""
        if not self.sunday_rota:
            return None
        return self.sunday_rota[(sunday.toordinal() // 7) % len(self.sunday_rota)]

    def person(self, key: int) -> Person:
        return self.people[key]

    def map(self, number: str) -> MapDef:
        return next(m for m in self.maps if m.number == number)

    @property
    def group_numbers(self) -> list[int]:
        return sorted({p.group_no for p in self.people if p.group_no is not None})


def _names(rng: random.Random, count: int) -> list[str]:
    names: list[str] = []
    while len(names) < count:
        candidate = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
        if candidate not in names and candidate not in CANARY_NAMES:
            names.append(candidate)
    return names


def _people(rng: random.Random) -> list[Person]:
    generated = iter(_names(rng, 60))
    people: list[Person] = []
    # 5 Saturday groups of 6; the four canaries are spread across groups.
    for group_no in range(1, 6):
        for slot in range(6):
            if slot == 0 and group_no <= len(CANARY_NAMES):
                name = CANARY_NAMES[group_no - 1]
            else:
                name = next(generated)
            people.append(Person(key=len(people), name=name, group_no=group_no))
    # Weekday leaders: Mon to Wed lead from inside a Saturday group, Thu and Fri are in no numbered group.
    for day, member_key in zip(("Mon", "Tue", "Wed"), (1, 8, 15), strict=True):
        people[member_key] = replace(people[member_key], leads=day)
    for day in ("Thu", "Fri"):
        people.append(Person(key=len(people), name=next(generated), leads=day))
    # Sunday rota: two Saturday-group members and one person in no numbered group take turns.
    for member_key in (20, 27):
        people[member_key] = replace(people[member_key], sunday_rota=True)
    people.append(Person(key=len(people), name=next(generated), sunday_rota=True))
    # Former members: only in older history, so they show up as unmatched names.
    for _ in range(8):
        people.append(Person(key=len(people), name=next(generated), former=True))
    # Spelling variants, to exercise name normalising (punctuation and accents).
    quxley = CANARY_NAMES.index("Quxley Fakename") * 6  # first slot of group 2
    people[quxley] = replace(people[quxley], variant="Quxley Fake-name")
    people[13] = replace(people[13], name="Zoë Brindlewick", variant="Zoe Brindlewick")  # not a canary slot
    return people


def _maps() -> list[MapDef]:
    maps = []
    for locality_type, place, count, prefix in LOCALITIES:
        for n in range(1, count + 1):
            maps.append(
                MapDef(f"{prefix}-{n:02d}", "Territory", locality_type, place, f"{locality_type} - {place} {n}", True)
            )
    maps.append(MapDef("01", "Phone/Letters", None, None, "Phone and letters", False))
    maps.append(MapDef("R00", "Overview", None, None, "Rural overview", False))
    return maps


def _snap_towards_friday(rng: random.Random, day: date) -> date:
    if rng.random() < 0.14:  # Friday is the most common check-out day (brief section 7)
        return day - timedelta(days=(day.weekday() - 4) % 7)
    return day


def _pick_person(rng: random.Random, people: list[Person], on: date, reliable_from: date) -> int:
    current = [p for p in people if not p.former]
    if on >= reliable_from:
        leaders = [p for p in current if p.leads or p.sunday_rota]
        pool = leaders if rng.random() < 0.15 else [p for p in current if p.group_no]
    else:
        pool = [p for p in people if p.former] if rng.random() < 0.4 else current
    return rng.choice(pool).key


def build_world(seed: int = 7, as_of: date = date(2026, 12, 5), reliable_from: date = date(2025, 12, 7)) -> World:
    rng = random.Random(seed)
    people = _people(rng)
    maps = _maps()
    start = date(2020, 1, 6)
    history: list[Checkout] = []

    for m in maps:
        if not m.in_coverage:
            continue
        check_out = _snap_towards_friday(rng, start + timedelta(days=rng.randint(0, 90)))
        while check_out <= as_of:
            days = rng.randint(2, 45) if rng.random() > 0.04 else rng.randint(120, 200)
            check_in = check_out + timedelta(days=days)
            key = _pick_person(rng, people, check_out, reliable_from)
            person = people[key]
            row = Checkout(
                m.number, key, check_out, check_in if check_in <= as_of else None, campaign=rng.random() < 0.05
            )
            if person.variant and rng.random() < 0.3:
                row.written_name = person.variant
            if m.place in TYPO_PLACES and rng.random() < 0.05:
                row.written_map_name = m.name.replace(m.place, TYPO_PLACES[m.place])
            history.append(row)
            if row.check_in is None:
                break
            check_out = _snap_towards_friday(rng, check_in + timedelta(days=rng.randint(20, 220)))

    history.sort(key=lambda c: (c.check_out, c.map_number))
    # Data problems the importer must report, not fix (brief section 4).
    returned = [c for c in history if c.check_in is not None]
    for row in rng.sample(returned, 3):  # check-in before check-out
        row.check_out, row.check_in = row.check_in, row.check_out
    duplicate = rng.choice(returned)
    history.append(replace(duplicate))
    history.sort(key=lambda c: (c.check_out, c.map_number))

    # One map assigned after the history download: it is in the status export only.
    out_now = {c.map_number for c in history if c.check_in is None}
    candidate = next(m for m in maps if m.in_coverage and m.number not in out_now and m.place == "Emberly")
    pending = Checkout(candidate.number, _pick_person(rng, people, as_of, reliable_from), as_of, None)

    leaders: dict[str, int | None] = {day: None for day in (*LEADER_DAYS, "Sun")}
    for p in people:
        if p.leads:
            leaders[p.leads] = p.key
    world = World(
        seed,
        as_of,
        reliable_from,
        maps,
        people,
        history,
        pending,
        leaders,
        sunday_rota=[p.key for p in people if p.sunday_rota],
    )
    this_sunday = as_of + timedelta(days=6 - as_of.weekday())  # the schedule week runs Monday to Sunday
    world.leaders["Sun"] = world.sunday_leader(this_sunday)
    return world
