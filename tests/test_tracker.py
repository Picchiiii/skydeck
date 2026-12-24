"""Whole flights through the tracker, storage and REST API."""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from skydeck.app import create_app, mock_plan
from skydeck.flight.geo import Airports, distance_nm
from skydeck.flight.tracker import FlightTracker
from skydeck.sim.mock import STEP_S, MockFlight, MockSource, Stage
from skydeck.sim.telemetry import build_telemetry
from skydeck.storage import Storage
from tests.helpers import telemetry


@pytest.fixture(scope="module")
def airports():
    return Airports()


def test_airport_lookup(airports):
    assert airports.find(" lszh ").city == "Zurich"
    assert airports.find("ZZZZ") is None
    assert airports.nearest(46.2288, 6.0936).icao == "LSGG"
    assert airports.nearest(0.0, -30.0) is None
    assert airports.search("vidp")[0].icao == "VIDP"
    assert airports.search("zurich")[0].icao == "LSZH"
    assert airports.search("lyon")[0].icao == "LFLL"
    assert airports.search("Züri")[0].icao == "LSZH"
    assert airports.search("delhi")[0].icao == "VIDP"
    assert airports.search("z") == []


def test_distance():
    # London Heathrow to New York JFK.
    assert distance_nm(51.4706, -0.4619, 40.6394, -73.7793) == pytest.approx(2_991, abs=10)


@pytest.fixture(scope="module")
def flown(airports):
    """Fly the mock flight once; return storage, messages and tracker."""
    storage, messages = Storage(":memory:"), []
    tracker = FlightTracker(airports, storage, lambda k, d: messages.append((k, d)), mock_plan())
    flight, step = MockFlight(), 0
    while not (flight.stage is Stage.SHUTDOWN and flight.stage_time > 10):
        flight.step(STEP_S)
        step += 1
        if step % 2 == 0:
            tracker.update(build_telemetry(flight.raw()), 2 * STEP_S)
    yield storage, messages, tracker
    storage.close()


def test_a_normal_flight_has_only_the_expected_calls(flown):
    said = [d["say"] for kind, d in flown[1] if kind == "alert"]
    assert said == [
        "V 1", "Rotate", "Top of descent in two minutes", "Top of descent now",
        "1000", "500", "100", "50", "40", "30", "20", "10",
        "Smooth landing. 160 feet per minute",
    ]  # fmt: skip


def test_flight_is_logged(flown):
    storage = flown[0]
    book = storage.submit(storage.logbook).result()
    [flight], [landing] = book["flights"], book["landings"]
    assert (flight["departure"], flight["arrival"], flight["complete"]) == ("LSZH", "LSGG", True)
    assert 25 < flight["air_s"] / 60 < 30
    assert flight["block_s"] > flight["air_s"]
    assert 120 < flight["distance_nm"] < 135
    assert 1_100 < flight["fuel_used_kg"] < 1_400
    assert flight["max_alt_ft"] == pytest.approx(18_000, abs=20)
    assert landing["flight_id"] == flight["id"]
    assert book["totals"]["airports"] == 2
    assert (flight["airline"], flight["callsign"]) == ("SDK", "SDK101")
    [airline] = book["airlines"]
    assert (airline["airline"], airline["flights"]) == ("SDK", 1)
    [row] = csv.DictReader(io.StringIO(storage.submit(storage.logbook_csv).result()))
    assert (row["arrival"], row["landing_score"]) == ("LSGG", str(landing["score"]))


class Recorder:
    """Keeps the latest version of every flight."""

    def __init__(self):
        self.flights = {}

    def save_flight(self, flight):
        self.flights[flight.id] = flight

    def save_landing(self, *_): ...


def test_loading_another_flight_starts_a_new_entry(airports):
    store = Recorder()
    tracker = FlightTracker(airports, store, lambda *_: None)
    for _ in range(5):
        tracker.update(telemetry(), 0.1)
    tracker.update(telemetry(latitude=10.0), 0.1)
    tracker.save_progress()
    assert len(store.flights) == 2
    assert all(f.distance_nm < 1 for f in store.flights.values())


def test_a_lost_connection_continues_the_same_flight(airports):
    store = Recorder()
    tracker = FlightTracker(airports, store, lambda *_: None)
    tracker.update(telemetry(), 0.1)
    tracker.save_progress()
    tracker.update(telemetry(longitude=8.02), 1.0)  # a little further, 10 s later
    tracker.save_progress()
    assert len(store.flights) == 1


def test_far_destination_gives_sensible_descent_advice(airports):
    tracker = FlightTracker(airports, Recorder(), lambda *_: None)
    tracker.set_destination(airports.find("KLYO"))
    for _ in range(3):
        tracker.update(telemetry(vertical_speed=-1500.0), 0.1)
    assert tracker.snapshot()["phase"] == "descent"
    assert tracker.snapshot()["advice"].startswith("Too early to descend for KLYO")


def test_height_is_measured_from_the_wheels(airports):
    tracker, said = FlightTracker(airports, Recorder(), lambda *_: None), []
    tracker._emit = lambda kind, data: said.append(data["say"]) if kind == "alert" else None
    parked = {"on_ground": 1.0, "ground_speed": 0.0, "altitude_agl": 12.0}
    tracker.update(telemetry(**parked), 0.1)
    tracker._phases.phase = None  # now on approach in the same aircraft
    for agl in range(100, 12, -1):
        raw = {"altitude_agl": float(agl), "vertical_speed": -600.0, "gear_handle": 1.0}
        tracker.update(telemetry(**raw, ground_speed=130.0), 0.1)
    assert said[-1] == "10"


def make_client(path):
    app = create_app(lambda s, st: MockSource(s, st, start="cruise"), mock=True, database=path)
    return TestClient(app, base_url="http://127.0.0.1:8420", client=("127.0.0.1", 1))


def test_settings_api_merges_and_persists(tmp_path):
    path = tmp_path / "db.sqlite3"
    with make_client(path) as client:
        client.patch("/api/settings", json={"alerts": {"bank": False}, "reserve_kg": 1500})
        client.patch("/api/settings", json={"v_speeds": {"A": {"v1": 120}}})
        assert client.patch("/api/settings", json={"alerts": {"nope": True}}).status_code == 422
        assert client.patch("/api/settings", json={"bank_limit_deg": 500}).status_code == 422
        assert client.patch("/api/settings", json={"typo": 1}).status_code == 422
    with make_client(path) as client:
        saved = client.get("/api/settings").json()
        assert saved["reserve_kg"] == 1500
        assert saved["v_speeds"] == {"A": {"v1": 120, "vr": None}}
        assert {a["id"]: a["on"] for a in saved["alerts"]}["bank"] is False


def test_destination_and_connection_api(tmp_path):
    with make_client(tmp_path / "db.sqlite3") as client:
        reply = client.put("/api/destination", json={"icao": "lfpg"})
        assert reply.json()["destination"]["city"].startswith("Paris")
        assert client.put("/api/destination", json={"icao": "ZZZZ"}).status_code == 404
        assert client.put("/api/destination", json={"icao": None}).json()["destination"] is None
        assert client.get("/api/airports?q=gene").json()[0]["icao"] == "LSGG"
        assert client.get("/api/track").status_code == 200
        assert client.get("/api/logbook").json()["totals"]["flights"] >= 0
        assert client.get("/api/logbook.csv").text.startswith("\ufeffstarted_at,")
        connection = client.get("/api/connect").json()
        assert bool(connection["urls"]) == bool(connection["qr_svg"])


def test_newer_database_is_refused(tmp_path):
    import sqlite3

    path = tmp_path / "db.sqlite3"
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(RuntimeError, match="newer"):
        Storage(path)
