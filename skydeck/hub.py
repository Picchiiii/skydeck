"""Distributes simulator data to connected browsers.

Everything here runs on the event loop. Source threads must enter through
``loop.call_soon_threadsafe``.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from typing import Any

from skydeck.sim.source import SimStatus
from skydeck.sim.telemetry import RawValues, Telemetry, build_telemetry

log = logging.getLogger(__name__)

Message = dict[str, Any]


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
        self._clients: set[Client] = set()

    @property
    def client_count(self) -> int:
        """Number of connected browsers."""
        return len(self._clients)

    def add_client(self) -> Client:
        """Register a browser and queue the current state for it."""
        client = Client()
        client.push(self._status_message())
        if self.telemetry:
            client.push(self._telemetry_message(self.telemetry))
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
        self._broadcast(self._status_message())

    def on_sample(self, raw: RawValues) -> None:
        """Handle a raw sample from the source."""
        self.telemetry = build_telemetry(raw)
        if self._clients:
            self._broadcast(self._telemetry_message(self.telemetry))

    def _broadcast(self, message: Message) -> None:
        for client in self._clients:
            client.push(message)

    def _status_message(self) -> Message:
        return {"type": "status", "data": {"status": self.status.value}}

    @staticmethod
    def _telemetry_message(telemetry: Telemetry) -> Message:
        return {"type": "telemetry", "data": telemetry.to_dict()}
