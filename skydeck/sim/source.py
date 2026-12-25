"""What every simulator data source has in common."""

from __future__ import annotations

import queue
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from enum import StrEnum

from skydeck.sim.telemetry import RawValues


class SimStatus(StrEnum):
    """Connection state shown to the user."""

    WAITING = "waiting"  # MSFS is not running
    LOADING = "loading"  # connected, but no flight data is arriving
    MENU = "menu"  # connected, but no flight is active
    PAUSED = "paused"
    LIVE = "live"


# Polling rates in Hz. Parked aircraft barely change, so they cost less.
RATE_PARKED = 5.0
RATE_NORMAL = 10.0
RATE_TOUCHDOWN = 30.0

TOUCHDOWN_AGL_FT = 200.0
TOUCHDOWN_HOLD_S = 5.0


class RatePolicy:
    """Chooses how often to poll, trading detail against CPU use."""

    def __init__(self) -> None:
        self._fast_until = 0.0

    def rate(self, raw: RawValues, now: float) -> float:
        """Return the polling rate in Hz.

        Args:
            raw: Latest raw values.
            now: Monotonic time in seconds.
        """
        on_ground = float(raw.get("on_ground", 1.0)) > 0.5
        agl = float(raw.get("altitude_agl", 0.0))
        sinking = float(raw.get("vertical_speed", 0.0)) < 0
        if not on_ground and agl < TOUCHDOWN_AGL_FT and sinking:
            # Holding the fast rate after ground contact captures any bounce.
            self._fast_until = now + TOUCHDOWN_HOLD_S
        if now < self._fast_until:
            return RATE_TOUCHDOWN
        if on_ground and float(raw.get("ground_speed", 0.0)) < 1:
            return RATE_PARKED
        return RATE_NORMAL


MAX_COMMAND_AGE_S = 2.0

SampleCallback = Callable[[RawValues], None]
StatusCallback = Callable[[SimStatus], None]


class SimSource(ABC):
    """A background thread that produces raw samples and status changes.

    Callbacks run on the source's own thread; the receiver must hand the data
    over to the event loop itself.
    """

    def __init__(self, on_sample: SampleCallback, on_status: StatusCallback) -> None:
        self._on_sample = on_sample
        self._on_status = on_status
        self._status: SimStatus | None = None
        # Names the simulator refused. Replaced as a whole, so any thread can read it.
        self.problems: tuple[str, ...] = ()
        self._stop = threading.Event()
        self._commands: queue.SimpleQueue[tuple[float, str, int | None]] = queue.SimpleQueue()
        self._thread = threading.Thread(target=self._run, name=type(self).__name__, daemon=True)

    def start(self) -> None:
        """Start producing data."""
        self._thread.start()

    def stop(self) -> None:
        """Ask the thread to finish and wait briefly for it."""
        self._stop.set()
        self._thread.join(timeout=3)

    def send(self, command: str, value: int | None = None) -> None:
        """Pass a command to the simulator. Can be called from any thread.

        Args:
            command: Key from ``events.toml``.
            value: Number for commands that take one.
        """
        self._commands.put((time.monotonic(), command, value))

    def _waiting_commands(self) -> list[tuple[str, int | None]]:
        """Take the commands to run now.

        Late ones are dropped: after a lost connection, moving the gear lever
        as asked for a minute ago would be dangerous.
        """
        oldest = time.monotonic() - MAX_COMMAND_AGE_S
        commands = []
        while not self._commands.empty():
            sent, command, value = self._commands.get_nowait()
            if sent >= oldest:
                commands.append((command, value))
        return commands

    def _set_status(self, status: SimStatus) -> None:
        """Report a status, but only when it changes."""
        if status is not self._status:
            self._status = status
            self._on_status(status)

    @abstractmethod
    def _run(self) -> None:
        """Thread body. Must return soon after ``self._stop`` is set."""
