"""SimConnect bridge, driven by a fake DLL.

The fake speaks the real wire format but cannot prove that MSFS itself behaves
the same way; docs/DEVELOPMENT.md lists the checks to do in the simulator.
"""

import ctypes
import struct
import sys
import threading

import pytest

from skydeck.sim.bridge import (
    EVENT_PAUSE,
    EVENT_SIM,
    SimConnectSource,
    decode_sample,
    order_vars,
)
from skydeck.sim.simvars import SimVar, load_events, load_profiles, load_simvars
from skydeck.sim.source import SimStatus

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="uses the Windows API")


def data_message(definition, values, count=None):
    body = b"".join(
        v.encode().ljust(256, b"\0") if isinstance(v, str) else struct.pack("<d", v) for v in values
    )
    header = (40 + len(body), 4, 8, definition, 0, definition, 0, 1, 1, count or len(values))
    return struct.pack("<10I", *header) + body


def short_message(kind, *fields):
    return struct.pack(f"<{3 + len(fields)}I", 12 + 4 * len(fields), 4, kind, *fields)


class FakeDll:
    """Answers like SimConnect, with values that can be looked up by name."""

    DispatchProc = staticmethod(lambda function: function)

    def __init__(self, title="Cessna", unknown=(), running=True):
        self.title, self.unknown, self.running = title, set(unknown), running
        self.events, self.sent = {}, []
        self.queue, self.definitions, self.packet, self.opened = [], {}, 0, 0

    def Open(self, *_):
        if not self.running:
            raise OSError("E_FAIL")
        self.opened += 1
        self.definitions.clear()

    def Close(self, *_): ...
    def SubscribeToSystemEvent(self, *_): ...

    def MapClientEventToSimEvent(self, _handle, number, name):
        self.packet += 1
        self.events[number] = name.decode()
        if name.decode() in self.unknown:
            self.queue.append(short_message(1, 7, self.packet, 0))

    def TransmitClientEvent(self, _handle, _object, number, value, *_):
        self.packet += 1
        self.sent.append((self.events[number], value))

    def ClearDataDefinition(self, _handle, definition):
        self.definitions.pop(definition)

    def AddToDataDefinition(self, _handle, definition, name, unit, *_):
        self.packet += 1
        if name.decode() in self.unknown:
            self.queue.append(short_message(1, 7, self.packet, 0))
        else:
            self.definitions.setdefault(definition, []).append((name.decode(), unit))

    def GetLastSentPacketID(self, _handle, pointer):
        pointer._obj.value = self.packet

    def RequestDataOnSimObject(self, _handle, _request, definition, *_):
        values = [
            self.title if u is None else float(len(n)) for n, u in self.definitions[definition]
        ]
        self.queue.append(data_message(definition, values))

    def CallDispatch(self, _handle, callback, _context):
        if self.queue:
            message = self.queue.pop(0)
            callback(ctypes.create_string_buffer(message, len(message)), len(message), None)


class Recorder:
    """Collects callbacks and waits for conditions."""

    def __init__(self):
        self.samples, self.statuses = [], []
        self.changed = threading.Condition()

    def sample(self, raw):
        with self.changed:
            self.samples.append(raw)
            self.changed.notify_all()

    def status(self, status):
        with self.changed:
            self.statuses.append(status)
            self.changed.notify_all()

    def wait(self, condition):
        with self.changed:
            assert self.changed.wait_for(condition, timeout=5)


@pytest.fixture
def run(monkeypatch):
    """Start a source against a fake DLL and stop it afterwards."""
    monkeypatch.setattr("skydeck.sim.bridge.RECONNECT_S", 0.05)
    started = []

    def start(dll):
        recorder, simvars = Recorder(), load_simvars()
        source = SimConnectSource(
            recorder.sample, recorder.status, simvars, load_profiles(simvars), load_events(), dll
        )
        source.start()
        started.append(source)
        recorder.source = source
        return recorder

    yield start
    for source in started:
        source.stop()
        assert not source._thread.is_alive()


def test_decode_puts_values_under_the_right_keys():
    simvars = order_vars(
        [SimVar("title", "T", "string"), SimVar("a", "A", "feet"), SimVar("b", "B", "feet")]
    )
    assert decode_sample(data_message(1, [1.5, 2.5, "Jet"]), simvars) == {
        "a": 1.5,
        "b": 2.5,
        "title": "Jet",
    }


def test_decode_refuses_mismatched_messages():
    simvars = [SimVar("a", "A", "feet"), SimVar("b", "B", "feet")]
    assert decode_sample(data_message(1, [1.0]), simvars) is None
    assert decode_sample(data_message(1, [1.0, 2.0], count=3), simvars) is None


@windows_only
def test_reads_values(run):
    recorder = run(FakeDll())
    recorder.wait(lambda: recorder.samples and SimStatus.LIVE in recorder.statuses)
    assert recorder.samples[0]["title"] == "Cessna"
    assert recorder.samples[0]["ias"] == len("AIRSPEED INDICATED")
    assert recorder.statuses[:2] == [SimStatus.LOADING, SimStatus.LIVE]


@windows_only
def test_unknown_variable_does_not_shift_the_others(run):
    recorder = run(FakeDll(unknown=["PLANE ALTITUDE"]))
    recorder.wait(lambda: recorder.samples)
    raw = recorder.samples[0]
    assert "altitude_msl" not in raw
    assert raw["longitude"] == len("PLANE LONGITUDE")
    assert raw["altitude_agl"] == len("PLANE ALT ABOVE GROUND")


@windows_only
def test_aircraft_profile_switches_variables(run):
    dll = FakeDll(title="FlyByWire A32NX")
    recorder = run(dll)
    recorder.wait(lambda: recorder.samples)
    assert recorder.samples[0]["ap_master"] == len("L:A32NX_AUTOPILOT_ACTIVE")
    dll.title = "Cessna"
    recorder.wait(lambda: recorder.samples[-1]["title"] == "Cessna")
    assert recorder.samples[-1]["ap_master"] == len("AUTOPILOT MASTER")


@windows_only
def test_waits_for_the_sim_and_reconnects_after_it_quits(run):
    dll = FakeDll(running=False)
    recorder = run(dll)
    recorder.wait(lambda: recorder.statuses == [SimStatus.WAITING])
    dll.running = True
    recorder.wait(lambda: SimStatus.LIVE in recorder.statuses)
    dll.queue.append(short_message(3))
    recorder.wait(lambda: recorder.statuses.count(SimStatus.LIVE) == 2)
    assert recorder.statuses.count(SimStatus.WAITING) == 2
    assert dll.opened == 2


@windows_only
def test_pause_and_menu_states(run):
    dll = FakeDll()
    recorder = run(dll)
    for event, value, expected in [
        (EVENT_PAUSE, 4, SimStatus.PAUSED),
        (EVENT_PAUSE, 0, SimStatus.LIVE),
        (EVENT_SIM, 0, SimStatus.MENU),
        (EVENT_SIM, 1, SimStatus.LIVE),
    ]:
        dll.queue.append(short_message(4, 0, event, value))
        recorder.wait(lambda expected=expected: recorder.statuses[-1:] == [expected])


def wait_for_sent(recorder, dll, count):
    recorder.wait(lambda: len(dll.sent) >= count)  # samples keep arriving meanwhile
    return dll.sent


@windows_only
def test_commands_become_events(run):
    dll = FakeDll()
    recorder = run(dll)
    recorder.wait(lambda: recorder.samples)
    for command, value in [("parking_brake_on", None), ("ap_heading", 270), ("gear_up", None)]:
        recorder.source.send(command, value)
    expected = [("PARKING_BRAKE_SET", 1), ("HEADING_BUG_SET", 270), ("GEAR_UP", 0)]
    assert wait_for_sent(recorder, dll, 3) == expected
    recorder.source.send("parking_brake_off")
    assert wait_for_sent(recorder, dll, 4)[-1] == ("PARKING_BRAKE_SET", 0)
    assert len(dll.events) == 3  # each name is registered once


@windows_only
def test_profile_replaces_events(run):
    dll = FakeDll(title="FlyByWire A32NX", unknown=["A32NX.FCU_AP_1_PUSH"])
    recorder = run(dll)
    recorder.wait(lambda: recorder.samples)
    recorder.source.send("ap_on")
    recorder.source.send("ap_altitude", 12000)
    sent = wait_for_sent(recorder, dll, 2)
    assert sent == [("A32NX.FCU_AP_1_PUSH", 0), ("A32NX.FCU_ALT_SET", 12000)]
    count = len(recorder.samples)
    recorder.wait(lambda: len(recorder.samples) > count + 2)  # goes on after the rejection


@windows_only
def test_late_commands_are_dropped(run, monkeypatch):
    dll = FakeDll(running=False)
    recorder = run(dll)
    recorder.wait(lambda: recorder.statuses)
    recorder.source.send("gear_up")
    monkeypatch.setattr("skydeck.sim.source.MAX_COMMAND_AGE_S", -1.0)
    dll.running = True
    recorder.wait(lambda: len(recorder.samples) > 2)
    assert dll.sent == []


@windows_only
def test_real_dll_loads_and_reports_a_missing_sim():
    """Checks our argument types against the real bindings, without MSFS."""
    from skydeck.sim.bridge import load_dll

    dll = load_dll()
    assert callable(dll.DispatchProc(lambda *_: None))
    names = (
        "Open", "Close", "CallDispatch", "RequestDataOnSimObject", "GetLastSentPacketID",
        "MapClientEventToSimEvent", "TransmitClientEvent",
    )  # fmt: skip
    for name in names:
        assert hasattr(dll, name)
