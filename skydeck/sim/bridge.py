"""Reads live data from MSFS through SimConnect.

This uses the DLL bindings of the ``SimConnect`` package but not its
``AircraftRequests`` class, which fetches variables one at a time and sleeps at
least 10 ms for each. Here a single data definition returns every variable in
one message, from one simulation frame.
"""

from __future__ import annotations

import ctypes
import logging
import struct
import time
from collections.abc import Sequence
from ctypes import wintypes
from pathlib import Path
from typing import Any

from skydeck.sim.simvars import (
    AircraftProfile,
    SimEvent,
    SimVar,
    apply_profile,
    find_profile,
)
from skydeck.sim.source import (
    RATE_PARKED,
    RatePolicy,
    SampleCallback,
    SimSource,
    SimStatus,
    StatusCallback,
)

log = logging.getLogger(__name__)

RECONNECT_S = 5.0
NO_DATA_S = 3.0

RECV_EXCEPTION = 1
RECV_QUIT = 3
RECV_EVENT = 4
RECV_SIMOBJECT_DATA = 8

EXCEPTION_NAME_UNRECOGNIZED = 7

EVENT_SIM = 1000
EVENT_PAUSE = 1001

PERIOD_ONCE = 1
DATATYPE_FLOAT64 = 4
DATATYPE_STRING256 = 9
STRING_SIZE = 256
UNUSED = 0xFFFFFFFF
USER_OBJECT = 0

FIRST_EVENT_ID = 2000  # ids for events we send
PRIORITY_HIGHEST = 1
FLAG_GROUPID_IS_PRIORITY = 0x10

# SIMCONNECT_RECV_SIMOBJECT_DATA is ten DWORDs followed by the values.
DATA_HEADER = struct.Struct("<10I")


def order_vars(simvars: Sequence[SimVar]) -> list[SimVar]:
    """Put numbers before strings, the layout ``decode_sample`` expects."""
    return sorted(simvars, key=lambda v: v.is_string)


def decode_sample(message: bytes, simvars: Sequence[SimVar]) -> dict[str, float | str] | None:
    """Decode a SIMOBJECT_DATA message.

    Args:
        message: The whole message, header included.
        simvars: Requested variables in definition order, numbers first.

    Returns:
        Values by key, or None if the message does not match the definition.
        Decoding it anyway would silently assign values to the wrong variables.
    """
    numbers = [v for v in simvars if not v.is_string]
    strings = [v for v in simvars if v.is_string]
    size = DATA_HEADER.size + 8 * len(numbers) + STRING_SIZE * len(strings)
    if len(message) < size or DATA_HEADER.unpack_from(message)[9] != len(simvars):
        return None
    values = struct.unpack_from(f"<{len(numbers)}d", message, DATA_HEADER.size)
    result: dict[str, float | str] = {v.key: x for v, x in zip(numbers, values, strict=True)}
    offset = DATA_HEADER.size + 8 * len(numbers)
    for var in strings:
        text = message[offset : offset + STRING_SIZE].split(b"\0", 1)[0]
        result[var.key] = text.decode("utf-8", "replace")
        offset += STRING_SIZE
    return result


class SimConnectSource(SimSource):
    """Live data source. Reconnects for as long as the app runs."""

    def __init__(
        self,
        on_sample: SampleCallback,
        on_status: StatusCallback,
        simvars: dict[str, SimVar],
        profiles: list[AircraftProfile],
        events: dict[str, SimEvent],
        dll: Any = None,
    ) -> None:
        """Create the source.

        Args:
            on_sample: Receives raw values.
            on_status: Receives status changes.
            simvars: Variables to read.
            profiles: Aircraft profiles.
            events: Events that can be sent, by command.
            dll: SimConnect bindings; loaded on first use when None. Tests pass a fake.
        """
        super().__init__(on_sample, on_status)
        self._simvars = simvars
        self._profiles = profiles
        self._events = events
        self._dll = dll
        self._inbox: list[bytes] = []
        self._reset()

    def _reset(self) -> None:
        """Clear everything that belongs to a single connection."""
        self._handle = wintypes.HANDLE()
        self._inbox.clear()
        self._quit = False
        self._sim_running = True
        self._paused = False
        self._definition_id = 0
        self._active_vars: list[SimVar] = []
        self._send_ids: dict[int, SimVar] = {}
        self._rejected: set[str] = set()
        self._event_ids: dict[str, int] = {}  # by event name
        self._event_packets: dict[int, str] = {}
        self._profile: AircraftProfile | None = None
        self._rates = RatePolicy()
        self._rate_hz = RATE_PARKED
        self._last_data = time.monotonic()
        self.problems = ()

    def _run(self) -> None:
        if self._dll is None:
            self._dll = load_dll()
        # Bound once and kept, because ctypes callbacks die with their last reference.
        self._callback = self._dll.DispatchProc(self._receive)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateEventW.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        signal = wintypes.HANDLE(kernel32.CreateEventW(None, False, False, None))
        try:
            while not self._stop.is_set():
                self._reset()
                try:
                    self._session(kernel32, signal)
                except OSError as error:
                    # Expected whenever MSFS is closed, so not worth a warning.
                    log.debug("SimConnect unavailable: %s", error)
                except Exception:
                    log.exception("SimConnect session failed; reconnecting")
                self._set_status(SimStatus.WAITING)
                self._stop.wait(RECONNECT_S)
        finally:
            kernel32.CloseHandle(signal)

    def _session(self, kernel32: Any, signal: wintypes.HANDLE) -> None:
        """Run one connection until the sim quits or the app stops."""
        dll = self._dll
        dll.Open(ctypes.byref(self._handle), b"SkyDeck", None, 0, signal, 0)
        try:
            log.info("Connected to MSFS")
            self._set_status(SimStatus.LOADING)
            dll.SubscribeToSystemEvent(self._handle, EVENT_SIM, b"Sim")
            dll.SubscribeToSystemEvent(self._handle, EVENT_PAUSE, b"Pause_EX1")
            self._define()
            next_poll = 0.0
            while not self._stop.is_set() and not self._quit:
                now = time.monotonic()
                if now >= next_poll:
                    self._request()
                    next_poll = now + 1 / self._rate_hz
                # Sleeps until SimConnect signals a message, so waiting is free.
                wait_ms = max(1, int((next_poll - now) * 1000))
                kernel32.WaitForSingleObject(signal, min(wait_ms, 200))
                self._drain()
                self._transmit()
                self._update_status()
        finally:
            try:
                dll.Close(self._handle)
            except OSError:
                log.debug("SimConnect was already closed")
            log.info("Disconnected from MSFS")

    # --- Requests -------------------------------------------------------------

    def _define(self) -> None:
        """Register the variables for the current aircraft."""
        if self._definition_id:
            self._dll.ClearDataDefinition(self._handle, self._definition_id)
        # A new id each time makes replies to the old definition recognisable.
        self._definition_id += 1
        self._send_ids.clear()
        wanted = apply_profile(self._simvars, self._profile)
        self._active_vars = order_vars([v for v in wanted if v.var not in self._rejected])
        for var in self._active_vars:
            self._dll.AddToDataDefinition(
                self._handle,
                self._definition_id,
                var.var.encode(),
                None if var.is_string else var.unit.encode(),
                DATATYPE_STRING256 if var.is_string else DATATYPE_FLOAT64,
                0.0,
                UNUSED,
            )
            packet = wintypes.DWORD()
            self._dll.GetLastSentPacketID(self._handle, ctypes.byref(packet))
            self._send_ids[packet.value] = var

    def _request(self) -> None:
        """Ask for one sample.

        Single requests on our own timer give a steady rate whatever the frame
        rate, and still work while the sim is paused.
        """
        self._dll.RequestDataOnSimObject(
            self._handle,
            self._definition_id,
            self._definition_id,
            USER_OBJECT,
            PERIOD_ONCE,
            0,
            0,
            0,
            0,
        )

    def _transmit(self) -> None:
        """Send waiting commands as simulator events."""
        for command, value in self._waiting_commands():
            event = self._events[command]
            name = self._profile.events.get(command, event.event) if self._profile else event.event
            if name not in self._event_ids:
                number = FIRST_EVENT_ID + len(self._event_ids)
                self._event_ids[name] = number
                self._dll.MapClientEventToSimEvent(self._handle, number, name.encode())
                packet = wintypes.DWORD()
                self._dll.GetLastSentPacketID(self._handle, ctypes.byref(packet))
                self._event_packets[packet.value] = name
            data = event.value if event.value is not None else value or 0
            log.debug("Sending %s %d", name, data)
            self._dll.TransmitClientEvent(
                self._handle,
                USER_OBJECT,
                self._event_ids[name],
                data,
                PRIORITY_HIGHEST,
                FLAG_GROUPID_IS_PRIORITY,
            )

    # --- Replies --------------------------------------------------------------

    def _receive(self, data: Any, size: int, _context: Any) -> None:
        """Copy a message out of SimConnect's buffer, valid only during the call."""
        self._inbox.append(ctypes.string_at(data, size))

    def _drain(self) -> None:
        """Handle every waiting message."""
        while True:
            self._dll.CallDispatch(self._handle, self._callback, None)
            if not self._inbox:
                return
            messages, self._inbox = self._inbox, []
            for message in messages:
                self._handle_message(message)

    def _handle_message(self, message: bytes) -> None:
        kind = struct.unpack_from("<3I", message)[2]
        if kind == RECV_SIMOBJECT_DATA:
            self._handle_data(message)
        elif kind == RECV_EVENT:
            _group, event, value = struct.unpack_from("<3I", message, 12)
            if event == EVENT_SIM:
                self._sim_running = bool(value)
            elif event == EVENT_PAUSE:
                self._paused = bool(value)
        elif kind == RECV_EXCEPTION:
            # The package's struct lists two fields that do not exist in the
            # real message, so read the three real ones directly.
            code, send_id, _index = struct.unpack_from("<3I", message, 12)
            self._handle_exception(code, send_id)
        elif kind == RECV_QUIT:
            self._quit = True

    def _handle_exception(self, code: int, send_id: int) -> None:
        if name := self._event_packets.get(send_id):
            log.warning("MSFS does not know the event '%s'", name)
            self.problems += (f"event {name}",)
            return
        var = self._send_ids.get(send_id)
        if var is None:
            log.debug("SimConnect exception %d (packet %d)", code, send_id)
            return
        reason = "unknown name" if code == EXCEPTION_NAME_UNRECOGNIZED else f"exception {code}"
        log.warning("MSFS rejected '%s' (%s); continuing without it", var.var, reason)
        # A rejected variable is missing from the reply and shifts all later
        # values, so the definition has to be rebuilt without it.
        self._rejected.add(var.var)
        self.problems += (f"variable {var.var} ({reason})",)
        self._define()

    def _handle_data(self, message: bytes) -> None:
        if DATA_HEADER.unpack_from(message)[3] != self._definition_id:
            return
        raw = decode_sample(message, self._active_vars)
        if raw is None:
            log.debug("Skipped a sample that does not match the definition")
            return
        now = time.monotonic()
        self._last_data = now
        self._rate_hz = self._rates.rate(raw, now)
        profile = find_profile(str(raw.get("title", "")), self._profiles)
        if profile is not self._profile:
            log.info("Aircraft profile: %s", profile.name if profile else "default")
            self._profile = profile
            self._define()
            return  # This sample was read with the previous aircraft's variables.
        self._on_sample(raw)

    def _update_status(self) -> None:
        if self._quit:
            return
        if time.monotonic() - self._last_data > NO_DATA_S:
            self._set_status(SimStatus.LOADING)
        elif not self._sim_running:
            self._set_status(SimStatus.MENU)
        elif self._paused:
            self._set_status(SimStatus.PAUSED)
        else:
            self._set_status(SimStatus.LIVE)


def load_dll() -> Any:
    """Load the SimConnect bindings shipped with the ``SimConnect`` package.

    Imported here because the package only works on Windows, and mock mode and
    the tests must not depend on it.
    """
    import SimConnect
    from SimConnect.Attributes import SimConnectDll

    return SimConnectDll(str(Path(SimConnect.__file__).with_name("SimConnect.dll")))
