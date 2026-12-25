"""Checks commands for the simulator, sends them and confirms the result."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass

from skydeck.hub import Hub
from skydeck.sim.source import SimSource, SimStatus
from skydeck.sim.telemetry import Telemetry

log = logging.getLogger(__name__)

CONFIRM_S = 3.0
CHECK_EVERY_S = 0.1
BRAKE_LIMIT_KT = 5.0


class ControlError(Exception):
    """A command was refused. The message can be shown to the user."""


# Whether the aircraft is in the wanted state; None if it does not say.
Reached = Callable[[Telemetry, int], bool | None]


def _state(field: str, wanted: bool) -> Reached:
    def reached(t: Telemetry, _value: int) -> bool | None:
        now = getattr(t, field)
        return None if now is None else now is wanted

    return reached


def _target(field: str, tolerance: float, turn: int = 0) -> Reached:
    def reached(t: Telemetry, value: int) -> bool | None:
        now = getattr(t, field)
        if now is None:
            return None
        off = abs(now - value)
        return (min(off % turn, turn - off % turn) if turn else off) <= tolerance

    return reached


def _gear_up(t: Telemetry) -> str | None:
    if t.gear_retractable is False:
        return "This aircraft has fixed gear."
    return None if t.on_ground is False else "The gear stays down on the ground."


def _gear_down(t: Telemetry) -> str | None:
    return "This aircraft has fixed gear." if t.gear_retractable is False else None


def _brake(t: Telemetry) -> str | None:
    slow = t.on_ground and t.gs_kt is not None and t.gs_kt < BRAKE_LIMIT_KT
    return None if slow else "Stop before you set the parking brake."


def _more_flaps(t: Telemetry) -> str | None:
    full = t.flaps_index is not None and t.flaps_max is not None and t.flaps_index >= t.flaps_max
    return "The flaps are fully extended." if full else None


def _less_flaps(t: Telemetry) -> str | None:
    return "The flaps are up." if t.flaps_index == 0 else None


def _frequency(field: str) -> Reached:
    def reached(t: Telemetry, value: int) -> bool | None:
        now = getattr(t, field)
        return None if now is None else abs(now * 1000 - value) < 3

    return reached


def _com_channel(khz: int) -> str | None:
    # Channels end in 00, 05, 10 or 15 within each 25 kHz; 20 does not exist.
    return None if khz % 25 in (0, 5, 10, 15) else "There is no such radio channel."


def _nav_channel(khz: int) -> str | None:
    return None if khz % 50 == 0 else "Navigation frequencies end in .00 or .05."


def _code(value: int) -> str | None:
    return None if set(str(value)) <= set("01234567") else "A code has only the digits 0 to 7."


@dataclass(frozen=True)
class Control:
    """Rules for one command."""

    reached: Reached | None = None
    refuse: Callable[[Telemetry], str | None] | None = None
    limits: tuple[int, int] | None = None  # only for commands with a value
    valid: Callable[[int], str | None] | None = None  # why a value within the limits is wrong
    moves: str | None = None  # value that changes, if the wanted one is not known before
    unit: str = ""  # unit of the limits, for the message


CONTROLS: dict[str, Control] = {
    "gear_up": Control(_state("gear_down", False), _gear_up),
    "gear_down": Control(_state("gear_down", True), _gear_down),
    "flaps_more": Control(None, _more_flaps, moves="flaps_index"),
    "flaps_less": Control(None, _less_flaps, moves="flaps_index"),
    "parking_brake_on": Control(_state("parking_brake", True), _brake),
    "parking_brake_off": Control(_state("parking_brake", False)),
    **{
        f"light_{name}_{word}": Control(_state(f"light_{name}", on))
        for name in ("landing", "taxi", "strobe", "beacon", "nav")
        for word, on in (("on", True), ("off", False))
    },
    "ap_on": Control(_state("ap_master", True)),
    "ap_off": Control(_state("ap_master", False)),
    "ap_heading_mode": Control(_state("ap_heading", True)),
    "ap_nav_mode": Control(_state("ap_nav", True)),
    "ap_approach_mode": Control(_state("ap_approach", True)),
    "ap_heading": Control(_target("ap_heading_target_deg", 1, 360), limits=(0, 360)),
    "ap_altitude": Control(_target("ap_altitude_target_ft", 50), limits=(0, 60_000)),
    "ap_speed": Control(_target("ap_speed_target_kt", 1), limits=(40, 600)),
    "com1_standby": Control(
        _frequency("com1_standby_mhz"), limits=(118_000, 136_990), valid=_com_channel, unit="kHz"
    ),
    "com1_swap": Control(moves="com1_active_mhz"),
    "nav1_standby": Control(
        _frequency("nav1_standby_mhz"), limits=(108_000, 117_950), valid=_nav_channel, unit="kHz"
    ),
    "nav1_swap": Control(moves="nav1_active_mhz"),
    "squawk": Control(_target("squawk", 0), limits=(0, 7777), valid=_code),
    "pause": Control(),
    "resume": Control(),
}


class Controls:
    """Runs commands from browsers. Who may do so is checked before."""

    def __init__(self, hub: Hub) -> None:
        self._hub = hub
        self.source: SimSource | None = None  # set when the source starts
        self.on_result: Callable[[str, str], None] = lambda _command, _result: None

    async def run(self, command: str, value: int | None = None) -> str:
        """Send a command and wait until the aircraft shows its effect.

        Args:
            command: Key of ``CONTROLS``.
            value: Number for commands that take one.

        Returns:
            ``done``, ``already`` if there was nothing to do, or ``unconfirmed``
            if the aircraft did not show the new state.

        Raises:
            ControlError: If the command is not possible now.
        """
        control = CONTROLS[command]
        if control.limits:
            low, high = control.limits
            if value is None or not low <= value <= high:
                if control.unit == "kHz":
                    raise ControlError(f"Enter {low / 1000:.3f} to {high / 1000:.3f} MHz.")
                raise ControlError(f"Enter a number from {low:,} to {high:,}.")
            if control.valid and (reason := control.valid(value)):
                raise ControlError(reason)
        elif value is not None:
            raise ControlError("This command takes no number.")
        check = self._check_for(command, control, value or 0)
        if check():
            return "already"
        if not self.source:
            raise ControlError("The simulator is not connected.")
        self.source.send(command, value)
        for _ in range(round(CONFIRM_S / CHECK_EVERY_S)):
            await asyncio.sleep(CHECK_EVERY_S)
            if check():
                self.on_result(command, "done")
                return "done"
        log.info("The aircraft did not confirm %s", command)
        self.on_result(command, "unconfirmed")
        return "unconfirmed"

    def _check_for(self, command: str, control: Control, value: int) -> Callable[[], bool | None]:
        """Refuse what is not possible now; return a test for the wanted state."""
        hub = self._hub
        if command in ("pause", "resume"):
            if hub.status not in (SimStatus.LIVE, SimStatus.PAUSED):
                raise ControlError("No flight is active.")
            wanted = SimStatus.PAUSED if command == "pause" else SimStatus.LIVE
            return lambda: hub.status is wanted
        if hub.status is SimStatus.PAUSED:
            raise ControlError("The simulator is paused. Continue first.")
        before = hub.telemetry
        if hub.status is not SimStatus.LIVE or before is None:
            raise ControlError("No flight is active.")
        if control.refuse and (reason := control.refuse(before)):
            raise ControlError(reason)
        if field := control.moves:
            start = getattr(before, field)
            return lambda: start is not None and getattr(hub.telemetry or before, field) != start
        return lambda: control.reached(hub.telemetry or before, value)
