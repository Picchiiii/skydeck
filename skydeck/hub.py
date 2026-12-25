"""Distributes simulator data to connected browsers.

Everything here runs on the event loop. Source threads must enter through
``loop.call_soon_threadsafe``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from skydeck.flight.checklists import ChecklistRunner
from skydeck.flight.tracker import FlightTracker
from skydeck.sim.source import SimStatus
from skydeck.sim.telemetry import RawValues, Telemetry, build_telemetry

if TYPE_CHECKING:  # The test needs the list of controls, which need the hub.
    from skydeck.simtest import SimTest
    from skydeck.voice.copilot import VoiceCopilot

log = logging.getLogger(__name__)

Message = dict[str, Any]

COPILOT_INTERVAL_S = 1.0
MAX_GAP_S = 1.0


class Client:
    """Outgoing messages for one browser.

    Only the newest telemetry is kept, so a phone on slow Wi-Fi skips samples
    instead of falling behind. All other messages are queued and never skipped.
    """

    def __init__(self) -> None:
        self._events: deque[Message] = deque()
        self._telemetry: Message | None = None
        self._ready = asyncio.Event()

    def push(self, message: Message) -> None:
        """Queue a message for sending."""
        if message["type"] == "telemetry":
            self._telemetry = message
        else:
            self._events.append(message)
        self._ready.set()

    def drop_telemetry(self) -> None:
        """Discard an unsent sample that is no longer valid."""
        self._telemetry = None

    async def next(self) -> Message:
        """Wait for the next message to send."""
        while True:
            if self._events:
                return self._events.popleft()
            if self._telemetry is not None:
                message, self._telemetry = self._telemetry, None
                return message
            self._ready.clear()
            await self._ready.wait()


class Hub:
    """Holds the latest simulator state and forwards changes to clients."""

    def __init__(self) -> None:
        self.status = SimStatus.WAITING
        self.telemetry: Telemetry | None = None
        self.tracker: FlightTracker | None = None
        self.checklists: ChecklistRunner | None = None
        self.simtest: SimTest | None = None
        self.voice: VoiceCopilot | None = None
        self.problems: Callable[[], Sequence[str]] = tuple  # what the simulator refused
        self._clients: set[Client] = set()
        self._last_sample = 0.0
        self._last_copilot = 0.0

    @property
    def client_count(self) -> int:
        """Number of connected browsers."""
        return len(self._clients)

    def add_client(self) -> Client:
        """Register a browser and queue the current state for it."""
        client = Client()
        if self.tracker:
            # First, so that nothing is drawn in the wrong units.
            client.push(self._units_message())
        client.push(self._status_message())
        if self.telemetry:
            client.push(self._telemetry_message(self.telemetry))
        if self.tracker:
            client.push({"type": "copilot", "data": self.tracker.snapshot()})
        if self.checklists:
            client.push({"type": "checklist", "data": self.checklists.snapshot()})
        if self.voice:
            client.push({"type": "voice", "data": self.voice.snapshot()})
        self._clients.add(client)
        return client

    def remove_client(self, client: Client) -> None:
        """Forget a browser."""
        self._clients.discard(client)

    def on_status(self, status: SimStatus) -> None:
        """Handle a status change from the source."""
        log.info("Simulator status: %s", status)
        self.status = status
        if status is SimStatus.WAITING:
            self.telemetry = None
            for client in self._clients:
                client.drop_telemetry()
        if status in (SimStatus.WAITING, SimStatus.MENU) and self.tracker:
            self.tracker.save_progress()
        self.broadcast("status", {"status": status.value})

    def on_sample(self, raw: RawValues) -> None:
        """Handle a raw sample from the source."""
        self.telemetry = build_telemetry(raw)
        if self._clients:
            self._send(self._telemetry_message(self.telemetry))
        now = time.monotonic()
        # Long gaps are menus or lost connections, not flying time.
        gap = min(now - self._last_sample, MAX_GAP_S)
        self._last_sample = now
        # Outside a flight the sim reports placeholder positions.
        if self.tracker is None or self.status is not SimStatus.LIVE:
            return
        try:
            self.tracker.update(self.telemetry, gap * (self.telemetry.sim_rate or 1.0))
            if self.checklists:
                self.checklists.update(self.telemetry)
            if self.simtest:
                self.simtest.update(self.telemetry, gap, self.problems())
        except Exception:
            # A fault in the co-pilot must not take the instruments down with it.
            log.exception("Flight tracking failed for one sample")
        if now - self._last_copilot >= COPILOT_INTERVAL_S:
            self._last_copilot = now
            self.send_copilot()
            if self.voice:
                self.voice.update()

    def send_copilot(self) -> None:
        """Send the co-pilot panel to every browser."""
        if self.tracker and self._clients:
            self.broadcast("copilot", self.tracker.snapshot())

    def send_units(self) -> None:
        """Send the chosen units to every browser."""
        self._send(self._units_message())

    def broadcast(self, kind: str, data: dict[str, Any]) -> None:
        """Send a message to every browser."""
        self._send({"type": kind, "data": data})

    def _send(self, message: Message) -> None:
        for client in self._clients:
            client.push(message)

    def _status_message(self) -> Message:
        return {"type": "status", "data": {"status": self.status.value}}

    def _units_message(self) -> Message:
        return {"type": "units", "data": self.tracker.settings.units.model_dump()}

    @staticmethod
    def _telemetry_message(telemetry: Telemetry) -> Message:
        return {"type": "telemetry", "data": telemetry.to_dict()}
