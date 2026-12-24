"""Flight plans, routes and their use by the tracker."""

import json
import sqlite3

import pytest

from skydeck.app import MOCK_PLAN, mock_plan
from skydeck.flight.alerts import _arrival_fuel, _low_fuel
from skydeck.flight.geo import Airports
from skydeck.flight.plan import manual_plan, parse_simbrief
from skydeck.flight.route import RouteTracker, Waypoint
from skydeck.flight.tracker import FlightTracker
from skydeck.settings import Settings, VSpeeds
from skydeck.storage import MIGRATIONS, Storage
from tests.helpers import telemetry


@pytest.fixture(scope="module")
def airports():
    return Airports()


@pytest.fixture
def ofp():
    return json.loads(MOCK_PLAN.read_text(encoding="utf-8"))


class NoStore:
    """Discards everything."""

    def save_flight(self, *_): ...

    def save_landing(self, *_): ...


def make_tracker(airports, plan=None):
    tracker = FlightTracker(airports, NoStore(), lambda *_: None)
    tracker.set_plan(plan)
    return tracker


def test_simbrief_plan(ofp):
    plan = parse_simbrief(ofp)
    assert (plan.origin.icao, plan.destination.icao, plan.alternate.icao) == (
        "LSZH",
        "LSGG",
        "LFLL",
    )
    assert (plan.callsign, plan.cruise_ft, plan.ete_min) == ("SDK101", 18_000, 28)
    assert (plan.fuel.ramp, plan.fuel.reserve) == (6200, 1100)
    # Speeds of the planned runway 28, not of the first one listed.
    assert (plan.takeoff.v1, plan.takeoff.vr, plan.takeoff.v2) == (132, 138, 142)
    names = [p.ident for p in plan.waypoints]
    assert names[0] == "LSZH" and names[-1] == "LSGG" and "TOD" not in names


def test_simbrief_pounds_and_airline(ofp):
    ofp["params"]["units"] = "lbs"
    ofp["general"].update(icao_airline="IGO", flight_number="2045")
    ofp["atc"] = {}
    plan = parse_simbrief(ofp)
    assert plan.fuel.ramp == pytest.approx(6200 * 0.4536, abs=1)
    assert (plan.airline_name, plan.callsign) == ("IndiGo", "IGO2045")


@pytest.mark.parametrize("empty", [None, {}, [], "", "0"])
def test_simbrief_with_empty_parts(ofp, empty):
    for name in ("alternate", "tlr", "navlog", "times", "atc", "aircraft", "fuel"):
        ofp[name] = empty
    plan = parse_simbrief(ofp)
    assert plan.alternate is None and plan.takeoff is None
    assert [p.ident for p in plan.waypoints] == ["LSZH", "LSGG"]


def test_simbrief_odd_values(ofp):
    ofp["alternate"] = [{}, ofp["alternate"]]
    ofp["general"]["flight_number"] = {}
    ofp["tlr"]["takeoff"]["runway"] = {
        "identifier": "28", "speeds_v1": "0", "speeds_vr": "140", "speeds_v2": {},
    }  # fmt: skip
    plan = parse_simbrief(ofp)
    assert plan.alternate.icao == "LFLL"
    assert (plan.takeoff.v1, plan.takeoff.vr) == (None, 140)
    with pytest.raises(ValueError):
        parse_simbrief({"fetch": {"status": "Success"}})


def test_manual_plan(airports):
    plan = manual_plan(airports.find("VIDP"), airports.find("VABB"), 35_000)
    assert plan.distance_nm == pytest.approx(614, abs=5)
    assert 85 < plan.ete_min < 100


L_ROUTE = [Waypoint("A", 0, 0), Waypoint("B", 0, 2), Waypoint("C", 2, 2)]


def test_distance_follows_the_route():
    route = RouteTracker(L_ROUTE)
    assert route.total_nm == pytest.approx(240, abs=1)
    here = route.locate(0.02, 1.0)
    assert (here.next.ident, round(here.next_nm)) == ("B", 60)
    assert here.remaining_nm == pytest.approx(180, abs=1)
    here = route.locate(1.0, 2.0)
    assert here.next.ident == "C"
    assert here.remaining_nm == pytest.approx(60, abs=1)
    assert route.locate(10, -20) is None


def test_shortcut_skips_waypoints():
    points = [Waypoint(str(i), 0, i / 10) for i in range(40)]
    route = RouteTracker(points)
    assert route.locate(0, 0.05).next.ident == "1"
    assert route.locate(0, 3.05).next.ident == "31"


def test_plan_speeds_belong_to_the_flight(airports):
    tracker = make_tracker(airports, mock_plan())
    title = "Test Jet"
    tracker.settings = Settings(v_speeds={title: VSpeeds(v1=100, vr=105)})
    at_zurich = {"latitude": 47.458, "longitude": 8.548, "on_ground": 1.0, "ground_speed": 15.0}
    for _ in range(80):
        tracker.update(telemetry(**at_zurich), 0.1)
    assert tracker.snapshot()["v_speeds"] == {"v1": 132, "vr": 138}
    assert tracker.snapshot()["callsign"] == "SDK101"
    assert tracker._trip.record.airline == "SDK"
    tracker.change_settings(Settings(v_speeds={title: VSpeeds(v1=101, vr=106)}))
    assert tracker.snapshot()["v_speeds"] == {"v1": 101, "vr": 106}


def test_plan_of_another_flight_is_not_used(airports):
    tracker = make_tracker(airports, mock_plan())
    at_geneva = {"latitude": 46.238, "longitude": 6.109, "on_ground": 1.0, "ground_speed": 15.0}
    for _ in range(80):
        tracker.update(telemetry(**at_geneva), 0.1)
    snapshot = tracker.snapshot()
    assert snapshot["v_speeds"] == {"v1": None, "vr": None}
    assert snapshot["advice"].startswith("Your plan starts at LSZH")
    assert tracker._trip.record.airline is None
    t = telemetry(**at_geneva)
    assert tracker._situation(t, tracker.phase, 0).plan_reserve_kg is None


def test_joining_in_the_air_shows_the_progress_on_the_planned_route(airports):
    tracker = make_tracker(airports, mock_plan())
    for _ in range(3):
        tracker.update(telemetry(latitude=46.95, longitude=7.45), 0.1)
    snapshot = tracker.snapshot()
    assert snapshot["departure"] == "LSZH"
    assert 0.3 < snapshot["route_done"] < 0.7
    assert tracker._trip.record.departure is None  # The logbook keeps only what it saw.
    # Off the plan, nobody knows how much of the trip is done.
    tracker.set_destination(airports.find("LFLL"))
    snapshot = tracker.snapshot()
    assert (snapshot["departure"], snapshot["route_done"]) == (None, None)


def test_route_is_not_started_before_takeoff(airports):
    tracker = make_tracker(airports, mock_plan())
    tracker.update(telemetry(latitude=47.458, longitude=8.548, on_ground=1.0), 0.1)
    assert tracker.snapshot()["route_done"] == 0


def test_diverting_allows_the_alternate_fuel(airports):
    tracker = make_tracker(airports, mock_plan())
    position = {"latitude": 46.95, "longitude": 7.45}
    for _ in range(3):
        tracker.update(telemetry(**position), 0.1)
    assert tracker.snapshot()["next_fix"]
    t = tracker._last
    assert tracker._situation(t, tracker.phase, 9000).plan_minimum_kg == 2000
    tracker.set_destination(airports.find("LFLL"))
    assert tracker.snapshot()["next_fix"] is None
    situation = tracker._situation(t, tracker.phase, 9000)
    assert (situation.plan_minimum_kg, situation.plan_reserve_kg) == (None, 1100)


def test_the_higher_reserve_counts(airports):
    tracker = make_tracker(airports, mock_plan())
    tracker.update(telemetry(latitude=46.95, longitude=7.45, fuel_weight=3000.0), 0.1)
    situation = tracker._situation(tracker._last, tracker.phase, 9000)
    assert situation.t.fuel_kg == pytest.approx(1361, abs=2)
    assert not _low_fuel(situation)
    situation.settings.reserve_kg = 1500
    assert _low_fuel(situation)
    situation.settings.reserve_kg = None
    assert not _arrival_fuel(situation)


def test_plan_survives_a_restart(tmp_path):
    path = tmp_path / "log.sqlite3"
    for _ in range(2):
        storage = Storage(path)
        plan, finished = storage.submit(storage.load_plan).result()
        storage.save_plan(mock_plan(), "old")
        storage.close()
    assert (plan, finished) == (mock_plan(), "old")


def test_old_logbook_is_upgraded(tmp_path):
    path = tmp_path / "log.sqlite3"
    old = sqlite3.connect(path)
    old.executescript(MIGRATIONS[0] + "PRAGMA user_version = 1;")
    columns = [row[1] for row in old.execute("PRAGMA table_info(flights)")]
    values = {"id": "x", "aircraft": "Old one", "started_at": "2026-01-01T10:00:00+00:00"}
    row = [values.get(name, 60) for name in columns]
    old.execute(f"INSERT INTO flights VALUES ({','.join('?' * len(row))})", row)
    old.commit()
    old.close()
    storage = Storage(path)
    book = storage.submit(storage.logbook).result()
    storage.close()
    assert [f["aircraft"] for f in book["flights"]] == ["Old one"]
    assert book["airlines"] == [] and book["flights"][0]["callsign"] is None
