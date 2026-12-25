"""PIN protection, command rules and the controls API."""

import asyncio
import contextlib

import pytest
from conftest import connect_device
from fastapi.testclient import TestClient

from skydeck import access as access_module
from skydeck.access import SESSION_S, Access, AccessError, hash_pin, is_this_pc
from skydeck.app import create_app
from skydeck.controls import CONTROLS, ControlError, Controls
from skydeck.hub import Hub
from skydeck.sim.mock import MockFlight, MockSource
from skydeck.sim.simvars import load_events, load_profiles, load_simvars
from skydeck.sim.source import SimStatus
from skydeck.sim.telemetry import build_telemetry
from tests.helpers import telemetry

# --- PIN ----------------------------------------------------------------------


class Clock:
    """Time that moves only when told to."""

    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def pin():
    saved, clock = [], Clock()
    access = Access(hash_pin("2468"), saved.append, clock)
    access.saved, access.time = saved, clock
    return access


def try_pin(access, pin):
    return asyncio.run(access.unlock(pin))


def test_right_and_wrong_pin(pin):
    token = try_pin(pin, "2468")
    assert pin.allows(token)
    assert not pin.allows(None) and not pin.allows("") and not pin.allows(token + "x")
    with pytest.raises(AccessError, match="Wrong PIN"):
        try_pin(pin, "2469")
    pin.time.now += SESSION_S + 1
    assert not pin.allows(token)


def test_guessing_is_locked_out(pin):
    for _ in range(5):
        with pytest.raises(AccessError, match="Wrong"):
            try_pin(pin, "0000")
    assert pin.wait_s == 30
    with pytest.raises(AccessError, match="Too many"):
        try_pin(pin, "2468")  # not even the right one
    pin.time.now += 31
    with pytest.raises(AccessError, match="Wrong"):
        try_pin(pin, "0000")
    assert pin.wait_s == 60
    pin.time.now += 61
    assert pin.allows(try_pin(pin, "2468"))
    with pytest.raises(AccessError) as error:
        try_pin(pin, "0000")
    assert error.value.wait_s == 0  # counting starts again


def test_parallel_guesses_do_not_pass_the_lock(pin, monkeypatch):
    checked = []
    real = access_module._matches
    monkeypatch.setattr(access_module, "_matches", lambda p, s: checked.append(p) or real(p, s))

    async def attack():
        guesses = (pin.unlock(f"{n:04}") for n in range(30))
        return await asyncio.gather(*guesses, return_exceptions=True)

    assert all(isinstance(r, AccessError) for r in asyncio.run(attack()))
    assert len(checked) == 5


def test_changing_the_pin_locks_all_devices(pin):
    token = try_pin(pin, "2468")
    asyncio.run(pin.change_pin("1357"))
    assert not pin.allows(token)
    assert "1357" not in pin.saved[0]
    assert try_pin(Access(pin.saved[0], pin.saved.append), "1357")
    asyncio.run(pin.change_pin(None))
    assert not pin.pin_set and pin.saved[-1] is None
    with pytest.raises(AccessError, match="No PIN"):
        try_pin(pin, "1357")


def test_this_pc():
    assert is_this_pc("127.0.0.1") and is_this_pc("::1") and is_this_pc("::ffff:127.0.0.1")
    assert not is_this_pc("192.168.1.5") and not is_this_pc("testclient")


# --- Commands -------------------------------------------------------------------


def test_every_command_has_an_event():
    assert load_events().keys() == CONTROLS.keys()
    for profile in load_profiles(load_simvars()):
        assert profile.events.keys() <= CONTROLS.keys()


class Aircraft:
    """A source that records commands and may react to them."""

    def __init__(self, hub, **reaction):
        self.hub, self.reaction, self.sent = hub, reaction, []

    def send(self, command, value):
        self.sent.append((command, value))
        if self.reaction:
            self.hub.telemetry = telemetry(**self.reaction)


@pytest.fixture
def fly(monkeypatch):
    monkeypatch.setattr("skydeck.controls.CONFIRM_S", 0.3)

    def run(command, value=None, reaction=None, status=SimStatus.LIVE, **raw):
        hub = Hub()
        hub.status, hub.telemetry = status, telemetry(**raw)
        controls = Controls(hub)
        controls.source = aircraft = Aircraft(hub, **(reaction or {}))
        return asyncio.run(controls.run(command, value)), aircraft.sent

    return run


def test_result_is_confirmed(fly):
    assert fly("gear_down", reaction={"gear_handle": 1.0}) == ("done", [("gear_down", None)])
    assert fly("gear_down") == ("unconfirmed", [("gear_down", None)])
    assert fly("gear_down", gear_handle=1.0) == ("already", [])
    assert fly("flaps_more", reaction={"flaps_index": 1.0})[0] == "done"
    assert fly("ap_heading", 360, {"ap_heading_target": 0.0}, ap_heading_target=90.0)[0] == "done"
    assert fly("ap_altitude", 12000, {"ap_altitude_target": 12000.0})[0] == "done"
    assert fly("light_nav_on")[0] == "unconfirmed"  # the aircraft does not report it


def test_radio_values_are_sent_as_simconnect_wants_them():
    events = load_events()
    assert events["com1_standby"].data(118_705) == 118_705_000
    assert events["squawk"].data(1200) == 0x1200 and events["squawk"].data(21) == 0x21
    assert events["parking_brake_on"].data(None) == 1 and events["ap_speed"].data(250) == 250
    assert [telemetry(transponder=float(v)).squawk for v in (0x7000, 0, 0x1299)] == [7000, 0, None]


@pytest.mark.parametrize(
    ("command", "value", "raw", "reason"),
    [
        ("gear_up", None, {"on_ground": 1.0, "gear_handle": 1.0}, "on the ground"),
        ("gear_up", None, {"on_ground": None, "gear_handle": 1.0}, "on the ground"),
        ("gear_up", None, {"gear_retractable": 0.0}, "fixed gear"),
        ("parking_brake_on", None, {}, "Stop before"),
        ("parking_brake_on", None, {"on_ground": 1.0, "ground_speed": 30.0}, "Stop before"),
        ("flaps_more", None, {"flaps_index": 4.0}, "fully extended"),
        ("flaps_less", None, {}, "flaps are up"),
        ("ap_altitude", 99_000, {}, "from 0 to 60,000"),
        ("ap_speed", None, {}, "Enter a number"),
        ("gear_down", 5, {}, "no number"),
        ("com1_standby", 117_000, {}, "118.000 to 136.990"),
        ("com1_standby", 118_020, {}, "no such radio channel"),
        ("nav1_standby", 110_330, {}, "end in"),
        ("squawk", 1280, {}, "digits 0 to 7"),
        ("gear_down", None, {"status": SimStatus.MENU}, "No flight"),
        ("gear_down", None, {"status": SimStatus.PAUSED}, "paused"),
        ("pause", None, {"status": SimStatus.WAITING}, "No flight"),
    ],
)
def test_dangerous_or_impossible_commands_are_refused(fly, command, value, raw, reason):
    with pytest.raises(ControlError, match=reason):
        fly(command, value, **raw)


def test_the_mock_obeys_every_command():
    flight = MockFlight()
    values = {"com1_standby": 118_705, "nav1_standby": 110_350, "squawk": 4321}
    for command in CONTROLS:
        value = values.get(command, 200)
        flight.apply(command, value if CONTROLS[command].limits else None)
        assert flight.raw().keys() == load_simvars().keys()
        if CONTROLS[command].reached:
            assert CONTROLS[command].reached(build_telemetry(flight.raw()), value), command


# --- API ------------------------------------------------------------------------


@contextlib.contextmanager
def browser(app, address):
    host = "localhost:8420" if address == "127.0.0.1" else "192.168.1.20:8420"
    client = TestClient(app, base_url=f"http://{host}", client=(address, 5000))
    if address != "127.0.0.1":
        connect_device(client)
    client.command = lambda command, value=None: client.post(
        "/api/controls", json={"command": command, "value": value}
    )
    yield client


def test_api(tmp_path):
    database = tmp_path / "log.sqlite3"
    app = create_app(lambda s, st: MockSource(s, st, start="cruise"), mock=True, database=database)
    with browser(app, "127.0.0.1") as pc, browser(app, "192.168.1.50") as phone, pc:
        for _ in range(200):
            if pc.get("/api/status").json()["status"] == "live":
                break
        # Without a PIN, nobody can do anything.
        assert pc.command("gear_down").status_code == 401
        assert phone.post("/api/controls/unlock", json={"pin": "2468"}).status_code == 403
        refused = phone.put("/api/controls/pin", json={"pin": "2468"})
        assert refused.status_code == 403 and "localhost" in refused.json()["detail"]
        assert pc.put("/api/controls/pin", json={"pin": "12a4"}).status_code == 422
        state = pc.put("/api/controls/pin", json={"pin": "2468"}).json()
        assert state == {
            "pin_set": True,
            "unlocked": False,
            "can_set_pin": True,
            "wait_s": 0,
            "pc_url": "http://localhost:8420",
        }

        assert phone.command("gear_down").status_code == 401
        assert phone.post("/api/controls/unlock", json={"pin": "1111"}).status_code == 403
        entered = phone.post("/api/controls/unlock", json={"pin": "2468"})
        cookie = entered.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie
        assert phone.get("/api/controls").json()["unlocked"]
        assert not pc.get("/api/controls").json()["unlocked"]  # each device by itself

        assert phone.command("light_nav_off").json() == {"result": "done"}
        assert phone.command("ap_altitude", 12000).json() == {"result": "done"}
        assert phone.get("/api/telemetry").json()["ap_altitude_target_ft"] == 12000
        assert phone.command("parking_brake_on").status_code == 409
        assert phone.command("self_destruct").status_code == 404
        assert phone.command("pause").json() == {"result": "done"}
        assert phone.get("/api/status").json()["status"] == "paused"
        assert phone.command("resume").json() == {"result": "done"}
        evil = {"Origin": "http://evil.example"}
        assert (
            phone.post("/api/controls", json={"command": "pause"}, headers=evil).status_code == 403
        )
        assert "pin" not in phone.get("/api/settings").text.lower()

        phone.post("/api/controls/lock")
        assert phone.command("gear_down").status_code == 401
        for _ in range(5):
            wrong = phone.post("/api/controls/unlock", json={"pin": "1111"})
        assert wrong.status_code == 429 and wrong.headers["retry-after"]

    restarted = create_app(lambda s, st: MockSource(s, st), mock=True, database=database)
    with browser(restarted, "127.0.0.1") as pc, pc:
        assert pc.get("/api/controls").json()["pin_set"]
