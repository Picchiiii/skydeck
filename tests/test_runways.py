"""Runway comparison for the landing."""

from itertools import pairwise

import pytest

from skydeck.flight.runways import Runways, compare, landing_distance_ft, surface_state

RUNWAYS = Runways()


def rank(icao, wdir=None, wspd=None, stall=104, wx="", planned="", elevation=1_400):
    metar = None if wspd is None else {"wdir": wdir, "wspd": wspd, "wxString": wx}
    return compare(RUNWAYS.at(icao), elevation, metar, stall, planned)


def test_data(airports):
    for icao, names in {
        "VIDP": {"09", "27", "10", "28", "11L", "29R", "11R", "29L"},
        "KLAX": {"06L", "24R", "06R", "24L", "07L", "25R", "07R", "25L"},
    }.items():
        assert {end.ident for end in RUNWAYS.at(icao)} == names
    large = airports.large()
    assert sum(bool(RUNWAYS.at(a.icao)) for a in large) > 0.97 * len(large)
    assert RUNWAYS.at("XXXX") == []
    ends = [end for found in RUNWAYS._by_airport.values() for end in found]
    assert all(0 <= end.heading <= 360 for end in ends)
    # The displaced threshold in Geneva shortens the landing on runway 04.
    assert {e.ident: e.length_ft for e in RUNWAYS.at("LSGG")} == {"04": 11_713, "22": 12_795}


@pytest.mark.parametrize(("wdir", "best"), [(220, "22"), (40, "04"), (280, "22"), (100, "04")])
def test_the_wind_decides(wdir, best):
    first = rank("LSGG", wdir, 15)["runways"][0]
    assert first["runway"] == best and first["best"] and first["headwind_kt"] > 0


def test_without_wind_the_plan_and_the_length_decide():
    assert rank("VIDP", 0, 0)["runways"][0]["runway"] in ("29R", "11L")
    planned = rank("VIDP", 0, 0, planned="28")
    assert planned["runways"][0]["runway"] == "28" and planned["runways"][0]["planned"]
    assert not any(r["best"] for r in rank("VIDP")["runways"])  # no report
    variable = rank("LSGG", "VRB", 12)["runways"]
    assert variable[0]["headwind_kt"] is None and not variable[0]["best"]


def test_a_weak_variable_wind_has_no_components_but_a_best_runway():
    first = rank("LSGG", "VRB", 2, planned="04")["runways"][0]
    assert (first["runway"], first["best"], first["headwind_kt"]) == ("04", True, None)


def test_the_planned_runway_is_always_listed():
    shown = rank("VIDP", 280, 20, planned="09")["runways"]
    assert shown[-1]["runway"] == "09" and len(shown) == 5


def test_landing_distance():
    airliner = landing_distance_ft(104, 0, 0, "dry")
    assert 5_000 < airliner < 6_500
    assert landing_distance_ft(40, 0, 0, "dry") < 1_600
    order = [
        landing_distance_ft(104, 20, 0, "dry"), airliner, landing_distance_ft(104, 0, 6_000, "dry"),
        landing_distance_ft(104, 0, 6_000, "wet"), landing_distance_ft(104, 0, 6_000, "snow"),
    ]  # fmt: skip
    assert all(a < b for a, b in pairwise(order))


def test_too_short_runways_come_last_and_are_never_the_best():
    ends = [e for e in RUNWAYS.at("LSGG") if e.ident == "22"]
    short = compare(ends, 0, {"wdir": 220, "wspd": 10}, 190)["runways"][0]
    assert short["long_enough"] is (short["length_ft"] >= short["needed_ft"])
    tiny = [type(ends[0])("22", 226, 2_000, 60, False), *RUNWAYS.at("LSGG")]
    ranked = compare(tiny, 0, {"wdir": 220, "wspd": 10}, 104)["runways"]
    assert ranked[-1]["length_ft"] == 2_000 and ranked[-1]["long_enough"] is False
    assert rank("LSGG", 220, 10, stall=0)["runways"][0]["needed_ft"] is None  # unknown aircraft


def test_surface():
    assert [surface_state(w) for w in ("", "BR", "-RA", "TSRA", "+SN", "FZRA")] == [
        "dry", "dry", "wet", "wet", "snow", "snow",
    ]  # fmt: skip
