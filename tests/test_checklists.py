"""Checklist files, automatic ticks and following the flight."""

import json

import pytest
from fastapi.testclient import TestClient

from skydeck.app import create_app, mock_plan
from skydeck.flight.checklists import ChecklistRunner, Library, load_library
from skydeck.flight.geo import Airports
from skydeck.flight.phases import Phase
from skydeck.flight.tracker import FlightTracker
from skydeck.settings import Settings
from skydeck.sim.mock import STEP_S, MockFlight, MockSource, Stage
from skydeck.sim.telemetry import build_telemetry
from tests.helpers import telemetry

LISTS = [
    {"title": "Start", "when": "before_start", "items": [
        {"item": "Parking brake", "action": "Set", "auto": {"parking_brake": True}},
        {"item": "Speeds", "action": "Known", "plan": "V1 {v1}"}]},
    {"title": "Taxi", "when": "taxi_out", "items": [{"item": "Controls", "action": "Checked"}]},
    {"title": "Climb", "when": "climb", "items": [
        {"item": "Gear", "action": "Up", "auto": {"gear_down": False}},
        {"item": "Lights", "action": "Off"}]},
    {"title": "Landing", "when": "approach", "items": [
        {"item": "Flaps", "action": "Set", "auto": {"flaps_index": {"min": 3}}}]},
    {"title": "After landing", "when": "taxi_in", "items": [{"item": "Flaps", "action": "Up"}]},
    {"title": "Shutdown", "when": "shutdown", "items": [{"item": "Lights", "action": "Off"}]},
]  # fmt: skip
FILE = {"name": "Test", "match": "test", "lists": LISTS}


class NoStore:
    """Discards everything."""

    def save_flight(self, *_): ...

    def save_landing(self, *_): ...


@pytest.fixture(scope="module")
def airports():
    return Airports()


@pytest.fixture
def run(airports, tmp_path):
    (tmp_path / "test.json").write_text(json.dumps(FILE), encoding="utf-8")
    library = load_library(tmp_path)
    tracker, sent = FlightTracker(airports, NoStore(), lambda *_: None), []
    runner = ChecklistRunner(
        tracker, Library({"test": library.files["test"]}), lambda _, d: sent.append(d)
    )

    def step(phase, **raw):
        # The tracker's own phases are tested elsewhere.
        tracker._phases.phase = phase
        runner.update(telemetry(**raw))
        return runner.snapshot()

    runner.step, runner.sent, runner.tracker = step, sent, tracker
    return runner


def open_title(snapshot):
    return snapshot["lists"][snapshot["current"]]["title"]


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Cessna Skyhawk G1000 Asobo", "c172"),
        ("Cessna 172 Skyhawk", "c172"),
        ("Airbus A320 Neo Asobo", "airbus"),
        ("Airbus A320 Neo FlyByWire", "airbus"),
        ("A32NX", "airbus"),
        ("FenixA320 CFM", "airbus"),
        ("FNX320 IAE", "airbus"),
        ("Airbus A330-900neo", "airbus"),
        ("A350-900", "airbus"),
        ("Boeing 787-10 Asobo", "boeing_widebody"),
        ("Boeing 747-8i Asobo", "boeing_widebody"),
        ("PMDG 777-300ER", "boeing_widebody"),
        ("PMDG 737-800 IndiGo", "boeing_737"),
        ("Boeing 737 MAX 8", "boeing_737"),
        ("Boeing F/A 18E Super Hornet Asobo", "fighter"),
        ("F-16C Viper", "fighter"),
        ("F-35A Lightning II", "fighter"),
        ("DA40-NG Asobo", "generic"),
        ("Cessna CJ4 Citation Asobo", "generic"),
        ("Pitts Special S2S", "generic"),
        ("Christen Eagle II", "generic"),
    ],
)
def test_aircraft_get_their_checklist(title, expected):
    library = load_library()
    assert library.errors == ()
    assert library.find(title) == expected


def test_choice_beats_the_title():
    library = load_library()
    assert library.find("DA40-NG", "c172") == "c172"
    assert library.find("DA40-NG", "deleted") == "generic"


def test_own_files(tmp_path):
    own = {**FILE, "name": "Mine", "match": "a320"}
    (tmp_path / "airbus.json").write_text(json.dumps(own), encoding="utf-8-sig")
    (tmp_path / "c172.json").write_text("{", encoding="utf-8")
    bad = json.loads(json.dumps(FILE))
    bad["lists"][0]["items"][0]["auto"] = {"parking_break": True}
    (tmp_path / "typo.json").write_text(json.dumps(bad), encoding="utf-8")
    library = load_library(tmp_path)
    assert library.files["airbus"].name == "Mine"
    assert library.files["c172"].name == "Cessna 172 Skyhawk"
    assert [e.split(":")[0] for e in library.errors] == ["c172.json", "typo.json"]
    assert "parking_break" in library.errors[1]


def test_automatic_ticks(run):
    snapshot = run.step(Phase.PARKED)
    assert [i["done"] for i in snapshot["lists"][0]["items"]] == [False, False]
    items = run.step(Phase.PARKED, parking_brake=1.0)["lists"][0]["items"]
    assert (items[0]["done"], items[0]["auto"]) == (True, True)
    assert not run.step(Phase.PARKED)["lists"][0]["items"][0]["done"]  # released again
    run.tick(0, 0, True)
    assert run.step(Phase.PARKED)["lists"][0]["items"][0]["done"]  # by hand stays
    run.tick(0, 1, True)
    assert run.step(Phase.PARKED)["lists"][0]["complete"]
    with pytest.raises(IndexError):
        run.tick(0, 2, True)
    with pytest.raises(IndexError):
        run.open(-1)


def test_distrusted_values_do_not_tick(run):
    run._library.files["test"].unreliable["jet"] = ["parking_brake"]
    assert not run.step(Phase.PARKED, parking_brake=1.0)["lists"][0]["items"][0]["done"]


def test_a_missing_value_does_not_tick(run):
    snapshot = run.step(Phase.CLIMB, gear_handle=None)
    assert not snapshot["lists"][2]["items"][0]["done"]


def test_lists_follow_the_flight(run):
    assert open_title(run.step(Phase.PARKED)) == "Start"
    assert open_title(run.step(Phase.TAXI)) == "Taxi"
    run.open(0)
    assert open_title(run.step(Phase.TAXI)) == "Start"  # chosen by hand
    assert open_title(run.step(Phase.TAKEOFF)) == "Start"  # nothing for takeoff
    assert open_title(run.step(Phase.CLIMB)) == "Climb"
    run.tick(2, 1, True)
    assert run.snapshot()["lists"][2]["complete"]
    assert open_title(run.step(Phase.CRUISE)) == "Climb"
    run.step(Phase.CLIMB)  # to a higher level: not needed again
    assert run.snapshot()["lists"][2]["complete"]
    assert open_title(run.step(Phase.APPROACH)) == "Landing"
    assert run.step(Phase.APPROACH, flaps_index=3.0)["lists"][3]["complete"]
    assert open_title(run.step(Phase.LANDED)) == "Landing"
    assert open_title(run.step(Phase.TAXI)) == "After landing"
    assert open_title(run.step(Phase.PARKED)) == "Shutdown"
    snapshot = run.step(Phase.TAXI)  # the next flight
    assert open_title(snapshot) == "Taxi"
    assert not any(i["done"] for part in snapshot["lists"] for i in part["items"])


def test_go_around_repeats_the_lists(run):
    run.step(Phase.CLIMB)
    run.tick(2, 1, True)
    run.step(Phase.APPROACH, flaps_index=3.0)
    snapshot = run.step(Phase.CLIMB, gear_handle=1.0)
    assert open_title(snapshot) == "Climb"
    assert not snapshot["lists"][2]["complete"] and not snapshot["lists"][3]["complete"]


def test_messages_only_on_change(run):
    for _ in range(5):
        run.step(Phase.PARKED)
    assert len(run.sent) == 1
    run.tick(0, 1, True)
    assert len(run.sent) == 2


def test_start_over_and_new_flight(run):
    run.step(Phase.LANDED)
    run.step(Phase.PARKED)
    run.tick(5, 0, True)
    run.start_over()
    assert open_title(run.snapshot()) == "Start"
    run.tick(0, 1, True)
    run.tracker.session += 1  # another flight was loaded
    assert not run.step(Phase.PARKED)["lists"][0]["items"][1]["done"]


def test_choice_in_the_settings(run):
    run._library.files["other"] = run._library.files["test"].model_copy(update={"name": "Other"})
    run.step(Phase.PARKED)
    run.tracker.change_settings(Settings(checklists={"Test Jet": "other"}))
    run.settings_changed()
    assert run.snapshot()["name"] == "Other"


def test_whole_mock_flight(airports):
    """Automatic ticks and stages with the built-in Airbus lists."""
    tracker = FlightTracker(airports, NoStore(), lambda *_: None, mock_plan())
    opened, seen = [], set()

    def note(_, data):
        title = open_title(data)
        if not opened or opened[-1] != title:
            opened.append(title)
        seen.update(
            (p["title"], i["item"], i["action"])
            for p in data["lists"]
            for i in p["items"]
            if i["auto"]
        )

    runner = ChecklistRunner(tracker, load_library(), note)
    flight, step = MockFlight(), 0
    while not (flight.stage is Stage.SHUTDOWN and flight.stage_time > 10):
        flight.step(STEP_S)
        step += 1
        if step % 4 == 0:
            t = build_telemetry(flight.raw())
            tracker.update(t, 4 * STEP_S)
            runner.update(t)
    assert opened == [
        "Cockpit preparation", "After start", "After takeoff", "Approach preparation",
        "Approach", "Landing", "After landing", "Parking",
    ]  # fmt: skip
    assert {
        ("Cockpit preparation", "Parking brake", "Set"),
        ("After start", "Flaps", "Configuration 1"),
        ("After takeoff", "Landing gear", "Up"),
        ("After takeoff", "Flaps", "Zero"),
        ("Landing", "Landing gear", "Down"),
        ("Landing", "Flaps", "Landing setting"),
        ("After landing", "Flaps", "Zero"),
        ("Parking", "Parking brake", "Set"),
    } <= seen


def test_api(tmp_path):
    app = create_app(lambda s, st: MockSource(s, st), mock=True, own_checklists=tmp_path)
    base = "http://127.0.0.1:8420"
    with TestClient(app, base_url=base, client=("127.0.0.1", 1)) as client:
        for _ in range(100):
            data = client.get("/api/checklist").json()
            if data["id"]:
                break
        assert (data["id"], data["current"]) == ("airbus", 0)
        actions = {i["item"]: i["action"] for i in data["lists"][0]["items"]}
        assert actions["Takeoff performance"] == "V1 132, rotate 138"
        assert actions["Fuel on board"] == "6,200 kg planned, checked"
        body = {"id": "airbus", "list": 0, "item": 2, "done": True}
        assert client.put("/api/checklist/item", json=body).json()["lists"][0]["items"][2]["done"]
        assert client.put("/api/checklist/item", json={**body, "item": 99}).status_code == 404
        assert client.put("/api/checklist/item", json={**body, "id": "c172"}).status_code == 409
        opened = client.put("/api/checklist/open", json={"id": "airbus", "list": 1}).json()
        assert opened["current"] == 1
        reset = client.post("/api/checklist/reset").json()
        assert reset["current"] == 0 and not reset["lists"][0]["items"][2]["done"]
        own = {**FILE, "match": "mock", "priority": 99}
        (tmp_path / "mine.json").write_text(json.dumps(own), encoding="utf-8")
        assert client.get("/api/checklist").json()["name"] == "Test"  # without a restart
