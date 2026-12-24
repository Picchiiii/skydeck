"""Recording, approach check, exports and the endpoints of single flights."""

import sqlite3
from datetime import date
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from skydeck.app import create_app
from skydeck.flight import export
from skydeck.flight.approach import assess_approach
from skydeck.flight.recording import Recording, pack, unpack
from skydeck.flight.roster import make_duty
from skydeck.flight.tracker import FlightRecord
from skydeck.sim.mock import MockSource
from skydeck.storage import MIGRATIONS, Storage
from tests.helpers import telemetry

HOST = "http://127.0.0.1:8420"


@pytest.fixture(scope="module")
def recorded(flown):
    """Return the logbook entry and the samples of the mock flight."""
    storage = flown[0]
    [flight] = storage.submit(storage.logbook).result()["flights"]
    data = storage.submit(lambda: storage.recording(flight["id"])).result()
    return flight, unpack(data), len(data)


def test_whole_flight_is_recorded_in_little_space(recorded):
    flight, columns, size = recorded
    assert flight["recorded"] is True
    assert len({len(values) for values in columns.values()}) == 1
    assert columns["t"] == sorted(columns["t"])
    assert columns["t"][-1] == pytest.approx(flight["block_s"], abs=30)
    assert max(columns["alt_msl_ft"]) == pytest.approx(18_000, abs=20)
    assert columns["on_ground"][0] and columns["on_ground"][-1]
    assert not all(columns["on_ground"])
    assert size < 60_000


def test_sampling_follows_the_flight():
    def samples(seconds, height, **raw):
        recording = Recording()
        for _ in range(seconds * 10):
            recording.add(telemetry(**raw), height, 0.1)
        return len(recording.columns["t"])

    assert samples(60, 20_000) in (12, 13)
    assert samples(60, 1_000) in range(58, 62)
    assert samples(60, 100) in range(116, 122)
    assert samples(60, 0, on_ground=1.0, ground_speed=0.0) == 1  # waiting at the gate


def test_touchdown_is_always_recorded():
    recording = Recording()
    recording.add(telemetry(), 5_000, 0.1)
    recording.add(telemetry(on_ground=1.0), 0, 0.1)
    assert recording.columns["on_ground"] == [False, True]


def test_mock_approach_is_stable(recorded):
    result = assess_approach(recorded[1])
    assert result["stable_from_ft"] == 1000
    assert [c["label"] for c in result["checks"]] == [
        "Gear down", "Flaps set", "Sink rate", "Bank angle", "Speed",
    ]  # fmt: skip


def approach(**late):
    """Return a straight approach; ``late`` gives other values by height."""
    recording = Recording()
    for height in [*range(1500, 0, -10), 0]:
        raw = {
            "altitude_agl": float(height), "vertical_speed": -700.0, "ias": 140.0,
            "gear_handle": 1.0, "gear_position": 1.0, "flaps_index": 3.0,
            "on_ground": float(height == 0),
        }  # fmt: skip
        for name, (above, value) in late.items():
            if height > above:
                raw[name] = value
        recording.add(telemetry(**raw), height, 1.0)
    return recording.columns


@pytest.mark.parametrize(
    ("late", "stable_from", "failed"),
    [
        ({}, 1000, []),
        ({"vertical_speed": (700, -1500.0)}, 500, ["Sink rate"]),
        ({"vertical_speed": (300, -1500.0)}, None, ["Sink rate"]),
        ({"flaps_index": (400, 0.0)}, None, ["Flaps set"]),
        ({"ias": (600, 190.0)}, 500, ["Speed"]),
        ({"bank": (450, 30.0)}, None, ["Bank angle"]),
        ({"vertical_speed": (1100, -3000.0)}, 1000, []),
    ],
)
def test_unstable_approaches(late, stable_from, failed):
    result = assess_approach(approach(**late))
    assert result["stable_from_ft"] == stable_from
    assert [c["label"] for c in result["checks"] if c["ok_from_ft"] != 1000] == failed


def test_approach_leaves_out_what_the_aircraft_does_not_have():
    columns = approach()
    columns["gear_retractable"] = [False] * len(columns["t"])
    columns["flaps_max"] = [0] * len(columns["t"])
    labels = [c["label"] for c in assess_approach(columns)["checks"]]
    assert labels == ["Sink rate", "Bank angle", "Speed"]


def test_no_landing_gives_no_judgement():
    recording = Recording()
    recording.add(telemetry(), 5_000, 1.0)
    assert assess_approach(recording.columns) is None


def test_exports_are_valid_xml(recorded):
    flight, columns, _ = recorded
    flight = {**flight, "aircraft": 'A320 <"&'}
    count = len(columns["t"])
    kml = ElementTree.fromstring(export.to_kml(flight, columns).encode())
    ns = {"k": "http://www.opengis.net/kml/2.2", "gx": "http://www.google.com/kml/ext/2.2"}
    assert kml.find("k:Document/k:description", ns).text == flight["aircraft"]
    assert len(kml.findall(".//k:when", ns)) == len(kml.findall(".//gx:coord", ns)) == count
    first = kml.find(".//k:coordinates", ns).text.split()[0].split(",")
    assert [float(first[0]), float(first[1])] == [columns["lon"][0], columns["lat"][0]]
    gpx = ElementTree.fromstring(export.to_gpx(flight, columns).encode())
    points = gpx.findall(".//{*}trkpt")
    assert len(points) == count
    assert float(points[0].find("{*}ele").text) == pytest.approx(432, abs=3)
    assert points[0].find("{*}time").text.endswith("Z")


def test_flight_endpoints(tmp_path, recorded):
    path = tmp_path / "db.sqlite3"
    storage = Storage(path)
    record = FlightRecord("abc", "2026-12-25T10:00:00+00:00", "A320", "VIDP", "VABB", airline="IGO")
    storage.save_flight(record)
    storage.save_recording("abc", recorded[1])
    storage.save_flight(FlightRecord("old", "2026-12-24T10:00:00+00:00", "A320", "VIDP", "VABB"))
    storage.close()
    app = create_app(lambda s, st: MockSource(s, st), mock=True, database=path)
    with TestClient(app, base_url=HOST, client=("127.0.0.1", 1)) as client:
        flight = client.get("/api/flights/abc").json()
        assert flight["operation_name"] == "IndiGo Virtual"
        assert flight["approach"]["stable_from_ft"] == 1000
        assert client.get("/api/flights/abc/recording").json() == recorded[1]
        kml = client.get("/api/flights/abc/kml")
        assert "skydeck-2026-12-25-VIDP-VABB.kml" in kml.headers["content-disposition"]
        assert client.get("/api/flights/abc/gpx").status_code == 200
        # A flight from before 0.7.0 has no recording.
        assert client.get("/api/flights/old").json()["approach"] is None
        assert client.get("/api/flights/old/recording").status_code == 404
        assert client.get("/api/flights/nope").status_code == 404

        change = client.patch("/api/flights/abc", json={"operation": ""}).json()
        assert (change["operation"], change["operation_name"]) == ("", "Personal")
        change = client.patch("/api/flights/abc", json={"operation": None}).json()
        assert change["operation"] == "IGO"
        assert client.patch("/api/flights/abc", json={"operation": "XXX"}).status_code == 422
        [route] = client.get("/api/routes").json()
        assert (route["departure"], route["flights"], len(route["path"])) == ("VIDP", 2, 2)
        assert "IndiGo Virtual" in client.get("/api/logbook.csv").text


def test_old_database_is_upgraded(tmp_path):
    path = tmp_path / "db.sqlite3"
    db = sqlite3.connect(path)
    for script in MIGRATIONS[:3]:
        db.executescript(script)
    db.execute("PRAGMA user_version = 3")
    db.execute("INSERT INTO flights VALUES ('a','2026-01-01T00:00:00+00:00','A320','VIDP','VABB',"
               "60,60,1,1,1,1,'AIC','AIC1')")  # fmt: skip
    db.commit()
    db.close()
    storage = Storage(path)
    [flight] = storage.submit(storage.logbook).result()["flights"]
    assert (flight["operation_name"], flight["recorded"]) == ("Air India Virtual", False)
    storage.close()


def test_removing_a_roster_entry_keeps_who_the_flight_was_for(tmp_path, airports):
    path = tmp_path / "db.sqlite3"
    ends = airports.find("VIDP"), airports.find("VABB")
    duty = make_duty(*ends, date.today(), virtual_airline="AIC")
    storage = Storage(path)
    storage.save_flight(FlightRecord("abc", "2026-12-25T10:00:00+00:00", "A320", "VIDP", "VABB"))
    storage.save_duty(duty.model_copy(update={"done": True, "flight_id": "abc"}))
    storage.close()
    app = create_app(lambda s, st: MockSource(s, st), mock=True, database=path)
    with TestClient(app, base_url=HOST, client=("127.0.0.1", 1)) as client:
        assert client.get("/api/flights/abc").json()["rostered"] is True
        client.post("/api/roster/remove", json={"ids": [duty.id]})
        flight = client.get("/api/flights/abc").json()
    assert (flight["rostered"], flight["operation"]) == (False, "AIC")


def test_packing_is_lossless():
    recording = Recording()
    recording.add(telemetry(), 5_000, 1.0)
    assert unpack(pack(recording.columns)) == recording.columns
