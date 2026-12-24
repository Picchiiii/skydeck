"""The roster, the roster maker and matching with flights."""

import datetime as dt
import random
from dataclasses import replace
from itertools import pairwise

import pytest
from fastapi.testclient import TestClient

from skydeck.app import create_app, mock_plan
from skydeck.flight.roster import (
    NETWORKS,
    Roster,
    destinations,
    estimate_min,
    make_duty,
    operation,
    plan_legs,
)
from skydeck.flight.tracker import FlightRecord, FlightTracker
from skydeck.sim.mock import MockSource
from tests.helpers import NoStore, telemetry

TODAY = dt.date.today()
AIRLINES = {"IGO": "IndiGo Virtual", "AIC": "Air India Virtual"}


@pytest.fixture
def duty(airports):
    def make(origin="VIDP", destination="VABB", days=0, **details):
        ends = airports.find(origin), airports.find(destination)
        return make_duty(*ends, TODAY + dt.timedelta(days=days), **details)

    return make


def flight(**changes):
    return replace(FlightRecord("f1", "2026-12-25T10:00:00", "A320", "VIDP", "VABB"), **changes)


def test_every_network_airport_exists(airports):
    codes = [c for n in NETWORKS.values() for part in n.values() for c in part.split()]
    assert [c for c in codes if airports.find(c) is None] == []


def test_a_landing_ticks_off_the_closest_matching_flight(duty):
    later, now, other = duty(days=3), duty(), duty("VABB", "VIDP")
    roster = Roster([later, now, other])
    roster.flown(flight(), AIRLINES)
    roster.flown(flight(), AIRLINES)  # Saved again after a second touchdown.
    assert [d.id for d in roster.sorted() if d.done] == [now.id]
    assert roster.of_flight("f1").id == now.id
    assert roster.next().id == other.id


def test_only_a_stop_on_the_way_does_not_count(duty):
    roster = Roster([duty()])
    roster.flown(flight(), AIRLINES)
    roster.flown(flight(arrival="VOBL"), AIRLINES)
    assert not roster.sorted()[0].done


def test_callsign_decides_between_equal_flights(duty):
    first, second = duty(callsign="IGO1"), duty(callsign="IGO2")
    roster = Roster([first, second])
    roster.flown(flight(callsign="IGO2"), AIRLINES)
    assert roster.of_flight("f1").id == second.id


@pytest.mark.parametrize(
    ("details", "changes"),
    [
        ({"days": 20}, {}),  # Too far away.
        ({"virtual_airline": "AIC"}, {"airline": "IGO"}),  # Another virtual airline.
        ({}, {"departure": None}),  # SkyDeck was started in the air.
        ({"origin": "VOBL"}, {}),
    ],
)
def test_flights_that_do_not_belong_to_the_roster(duty, details, changes):
    roster = Roster([duty(**details)])
    roster.flown(flight(**changes), AIRLINES)
    assert roster.next()


def test_who_a_flight_is_for(duty):
    rostered = duty(virtual_airline="AIC")
    assert operation("IGO", None, None, AIRLINES) == "IGO"
    assert operation("BAW", None, None, AIRLINES) == ""
    assert operation("AXB", rostered, None, AIRLINES) == "AIC"
    assert operation("IGO", rostered, "", AIRLINES) == ""


@pytest.mark.parametrize("international", [False, True])
@pytest.mark.parametrize("airline", ["IGO", "AIC", ""])
@pytest.mark.parametrize("count", [2, 3, 10, 40])
def test_made_rosters_are_flyable(airports, airline, international, count):
    base = airports.find("VIDP")
    choices = destinations(airports, airline, base, international)
    legs = plan_legs(choices, base, count, 180, random.Random(count))
    assert len(legs) == count
    assert legs[0][0] == legs[-1][1] == base
    for (a, b), (c, _) in pairwise(legs):
        assert b == c
        assert a != b
    ends = {code.icao for leg in legs for code in leg}
    if not international:
        assert {code[:2] for code in ends} <= {"VA", "VE", "VI", "VO"}
    for a, b in legs:
        assert make_duty(a, b, TODAY).minutes <= 180


def test_no_destination_in_range(airports):
    base = airports.find("NZSP")
    with pytest.raises(ValueError, match="NZSP"):
        plan_legs(airports.large(), base, 2, 60, random.Random())


def test_flight_time_estimate():
    assert estimate_min(615) == pytest.approx(120, abs=15)  # Delhi to Mumbai


def test_current_flight_shows_who_it_is_for(airports, duty):
    plan = mock_plan().model_copy(update={"airline": "IGO"})
    tracker = FlightTracker(airports, NoStore(), lambda *_: None, plan)
    at_gate = {"latitude": 47.4535, "longitude": 8.5565, "on_ground": 1.0, "ground_speed": 0.0}
    tracker.update(telemetry(**at_gate), 0.1)
    assert tracker.snapshot()["operation"] == {
        "code": "IGO", "name": "IndiGo Virtual", "rostered": False,
    }  # fmt: skip
    tracker.roster.add([duty("LSZH", "LSGG", virtual_airline="IGO")])
    assert tracker.snapshot()["operation"]["rostered"] is True


def test_next_flight_is_suggested_when_parked(airports, duty):
    tracker = FlightTracker(airports, NoStore(), lambda *_: None, roster=Roster([duty()]))
    tracker.update(telemetry(on_ground=1.0, ground_speed=0.0), 0.1)
    assert tracker.snapshot()["advice"] == "Next on your roster: VIDP to VABB."


def make_client(path):
    app = create_app(lambda s, st: MockSource(s, st), mock=True, database=path)
    return TestClient(app, base_url="http://127.0.0.1:8420", client=("127.0.0.1", 1))


def test_roster_api(tmp_path):
    path = tmp_path / "db.sqlite3"
    one = {"date": "2026-12-26", "virtual_airline": "IGO", "callsign": "igo2045",
           "origin": "vidp", "destination": "VABB"}  # fmt: skip
    with make_client(path) as client:
        [added] = client.post("/api/roster", json=one).json()["duties"]
        assert (added["callsign"], added["origin_city"]) == ("IGO2045", "New Delhi")
        assert client.post("/api/roster", json={**one, "origin": "ZZZZ"}).status_code == 404
        assert client.post("/api/roster", json={**one, "origin": "VABB"}).status_code == 422
        assert client.post("/api/roster", json={**one, "virtual_airline": "X"}).status_code == 422
        make = {"virtual_airline": "AIC", "base": "VABB", "start": "2026-12-27", "days": 3}
        made = client.post("/api/roster/make", json=make).json()["duties"]
        assert [d["date"][-2:] for d in made] == ["27", "27", "28", "28", "29", "29"]
        assert client.post("/api/roster/make", json={**make, "days": 31, "flights_per_day": 6}
                           ).status_code == 422  # fmt: skip
        gone = {"ids": [d["id"] for d in made] + ["unknown"]}
        assert len(client.post("/api/roster/remove", json=gone).json()["duties"]) == 1
        url = f"/api/roster/{added['id']}"
        assert client.patch(url, json={"done": True}).json()["duties"][0]["done"] is True
        assert client.patch("/api/roster/nope", json={"done": True}).status_code == 404
    with make_client(path) as client:
        [kept] = client.get("/api/roster").json()["duties"]
        assert kept["done"] is True


def test_virtual_airlines_can_be_changed(tmp_path):
    with make_client(tmp_path / "db.sqlite3") as client:
        client.patch("/api/settings", json={"virtual_airlines": {"BAW": "Speedbird Virtual"}})
        assert client.get("/api/roster").json()["virtual_airlines"] == {"BAW": "Speedbird Virtual"}
        bad = {"virtual_airlines": {"baw": "x"}}
        assert client.patch("/api/settings", json=bad).status_code == 422
