"""Map names: type and place from the real wording; possible typos flagged with a proposed edit."""

from core.ingest.map_names import flag_map_names
from core.ingest.pipeline import map_place


def test_map_place_reads_the_real_wording():
    assert map_place("City: Drayton (Parker St.)") == ("City", "Drayton")
    assert map_place("Rural: Greenmount to Nobby (East)") == ("Rural", "Greenmount to Nobby")
    assert map_place("Township: Greenmount") == ("Township", "Greenmount")
    assert map_place("Rural (Overview)") == (None, None)


def test_typos_are_flagged_with_a_proposed_edit():
    names = {
        "1": "City: Middle Ridge (Menzies ST.)",
        "2": "City: Middle Ridge (Audrey St.)",
        "3": "City: Miggle Ridge (Gerrard St.)",
        "4": "City: Darling Heights (Maplewoopd Dr.)",
        "5": "City: Darling Heights (Maplewood Dr.)",
        "6": "City: Darling Heights (Smart Dr.)",
        "7": "Township: Greenmount",
    }
    flags = {f.map_number: f for f in flag_map_names(names)}
    assert set(flags) == {"1", "3", "4", "5"}  # Maplewood and Maplewoopd are equally common: both flagged
    assert flags["1"].proposed == "City: Middle Ridge (Menzies St.)"
    assert flags["3"].proposed == "City: Middle Ridge (Gerrard St.)"
    assert "looks like" in flags["3"].reason
    assert "one of them may be misspelt" in flags["4"].reason


def test_review_card_needs_a_choice_per_flag_and_remembers_it():
    from app.import_flow import decide, review
    from core.ingest.decisions import name_flag_key

    flags = flag_map_names({"1": "City: Middle Ridge (Menzies ST.)", "2": "City: Middle Ridge (Audrey St.)"})
    assert len(flags) == 1
    key = name_flag_key(flags[0])
    assert key == "map_name|1|City: Middle Ridge (Menzies ST.)"
    _, open_items = decide(None, {}, {}, flags)
    assert open_items == ["Map names (2.5): 1 still to choose"]
    decisions, open_items = decide(None, {}, {"mn_0": "noted"}, flags)
    assert decisions == {key: "noted"} and open_items == []
    rv = review(None, {key: "noted"}, flags)  # decided earlier: collapsed, nothing to choose
    assert not rv.names_new and len(rv.names_done) == 1
    assert decide(None, {key: "noted"}, {}, flags) == ({}, [])


def test_decisions_for_names_no_longer_flagged_are_removed(tmp_path):
    from core.ingest.decisions import load_decisions, prune_name_decisions, save_decisions

    db = tmp_path / "coverage.db"
    still = flag_map_names({"1": "City: Middle Ridge (Menzies ST.)"})
    save_decisions(
        db,
        {
            "map_name|1|City: Middle Ridge (Menzies ST.)": "noted",
            "map_name|2|Fixed now": "noted",
            "overlap|49|2023-04-25|2023-05-06": "accept",
        },
    )
    assert prune_name_decisions(db, still) == 1
    assert set(load_decisions(db)) == {
        "map_name|1|City: Middle Ridge (Menzies ST.)",
        "overlap|49|2023-04-25|2023-05-06",
    }
