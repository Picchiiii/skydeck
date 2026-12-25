"""The guided test in the simulator."""

import re

import pytest
from conftest import connect_device
from fastapi.testclient import TestClient

from skydeck.app import WEB_DIR, create_app
from skydeck.controls import CONTROLS
from skydeck.sim.mock import STEP_S, MockFlight, MockSource, Stage
from skydeck.sim.simvars import load_profiles, load_simvars
from skydeck.sim.telemetry import build_telemetry
from skydeck.simtest import STEPS, Results, SimTest
from skydeck.storage import Storage
from tests.helpers import telemetry


@pytest.fixture
def test():
    sent, saved = [], []
    runner = SimTest(load_profiles(load_simvars()), lambda k, d: sent.append(d), saved.append)
    runner.sent, runner.saved = sent, saved
    return runner


def states(test):
    return {s["id"]: s["state"] for s in test.snapshot()["steps"]}


def test_a_flight_ticks_what_moves(test):
    flight = MockFlight()
    while not (flight.stage is Stage.SHUTDOWN and flight.stage_time > 10):
        for _ in range(10):
            flight.step(STEP_S)
        test.update(build_telemetry(flight.raw()), 0.5)
    result = states(test)
    seen = {name for name, state in result.items() if state == "ok"}
    # Navigation lights stay on and heading mode is never used in the mock flight.
    assert {s.id for s in STEPS if s.moved} - seen == {"lights", "ap_modes"}
    assert all(result[s.id] == "open" for s in STEPS if s.moved is None)
    assert test.snapshot()["missing"] == []


def test_answers_controls_and_problems_end_up_in_the_report(test):
    with pytest.raises(ValueError, match="Load an aircraft"):
        test.answer("fuel", "ok")
    test.update(telemetry(title="Fenix A320 CFM"), 1.0, ("event XYZ",))
    test.answer("fuel", "ok")
    test.answer("gear", "bad", "stays Down")
    test.control_result("gear_up", "unconfirmed")
    test.control_result("gear_down", "done")
    with pytest.raises(KeyError):
        test.answer("tea", "ok")
    shot = test.snapshot()
    assert shot["profile"] == "Fenix A320" and "tas_kt" in shot["missing"]
    controls = {c["command"]: c["state"] for c in shot["controls"]}
    assert controls.keys() == CONTROLS.keys()
    assert (controls["gear_up"], controls["gear_down"], controls["ap_on"]) == ("bad", "ok", "open")
    report = test.report()
    for line in (
        "=== Fenix A320 CFM ===", "fuel: works, answered", "gear: PROBLEM, answered (stays Down)",
        "gear_up: unconfirmed", "event XYZ", "tas_kt: MISSING", "lat: received",
    ):  # fmt: skip
        assert line in report
    assert "47" not in report  # the latitude
    test.answer("gear", None)
    assert states(test)["gear"] == "open"


def test_messages_only_on_changes(test):
    for _ in range(5):
        test.update(telemetry(), 1.0)
    assert len(test.sent) == 1
    test.update(telemetry(), 1.0, ("variable X",))
    assert len(test.sent) == 2 and test.sent[-1]["problems"] == ["variable X"]


def test_each_aircraft_has_its_own_results(test):
    test.update(telemetry(title="A"), 1.0)
    test.answer("fuel", "ok")
    test.update(telemetry(title="B"), 1.0)
    assert states(test)["fuel"] == "open"
    test.reset()
    test.update(telemetry(title="A"), 1.0)
    assert states(test)["fuel"] == "ok"
    test.reset()
    assert states(test)["fuel"] == "open"


def test_results_survive_a_restart(tmp_path):
    storage = Storage(tmp_path / "log.sqlite3")
    runner = SimTest([], lambda *_: None, storage.save_simtest)
    runner.update(telemetry(), 1.0)
    runner.answer("fuel", "bad", "too low")
    storage.close()
    storage = Storage(tmp_path / "log.sqlite3")
    loaded = storage.submit(storage.load_simtest).result()
    storage.close()
    assert loaded.aircraft["Test Jet"].notes == {"fuel": "too low"}
    assert isinstance(loaded, Results)


def test_every_shown_value_has_a_format_and_a_name():
    formats = (WEB_DIR / "js/format.js").read_text(encoding="utf-8")
    page = (WEB_DIR / "js/simtest.js").read_text(encoding="utf-8")
    names = re.search(r"const NAMES = {(.*?)};", page, re.S)[1]
    for name in {name for step in STEPS for name in step.shown}:
        assert re.search(rf"^  {name}[:,]", formats, re.M) and f"{name}:" in names


def test_api():
    app = create_app(lambda s, st: MockSource(s, st, start="cruise"), mock=True)
    host = "192.168.1.20:8420"
    with TestClient(app, base_url=f"http://{host}", client=("192.168.1.5", 1)) as client:
        connect_device(client)
        while not client.get("/api/simtest").json()["aircraft"]:
            pass
        body = {"step": "fuel", "answer": "bad", "note": "off"}
        steps = client.put("/api/simtest", json=body).json()["steps"]
        assert next(s for s in steps if s["id"] == "fuel")["note"] == "off"
        assert client.put("/api/simtest", json={**body, "step": "x"}).status_code == 404
        assert client.put("/api/simtest", json={**body, "answer": "maybe"}).status_code == 422
        report = client.get("/api/simtest/report")
        assert (
            "simulated flight" in report.text
            and "attachment" in report.headers["content-disposition"]
        )
        steps = client.delete("/api/simtest").json()["steps"]
        assert next(s for s in steps if s["id"] == "fuel")["state"] == "open"
