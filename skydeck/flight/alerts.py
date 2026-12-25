"""Decides what the co-pilot says, and when."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from skydeck.flight.phases import Phase
from skydeck.settings import Settings, VSpeeds
from skydeck.sim.telemetry import Telemetry

HEIGHT_CALLOUTS = (1000, 500, 100, 50, 40, 30, 20, 10)
CALLOUT_REARM_FT = 1_200
TOD_NOW_MIN = 0.3  # Slightly early, because starting down takes a moment.
DESCENDING = (Phase.CRUISE, Phase.DESCENT, Phase.APPROACH)


@dataclass(frozen=True, slots=True)
class Alert:
    """Something to say. ``level`` is callout, info, caution or warning."""

    id: str
    level: str
    text: str
    say: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready dictionary."""
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Situation:
    """Everything the rules look at."""

    t: Telemetry
    phase: Phase
    height_ft: float
    settings: Settings
    speeds: VSpeeds
    tod_min: float | None = None
    fuel_at_destination_kg: float | None = None
    plan_reserve_kg: float | None = None  # final reserve
    plan_minimum_kg: float | None = None  # reserve plus fuel to the alternate


def above(value: float | None, limit: float) -> bool:
    """Whether a value is known and above a limit."""
    return value is not None and value > limit


def _gear(s: Situation) -> bool:
    return (
        s.t.gear_retractable is not False
        and s.t.gear_down is False
        and s.phase in DESCENDING
        and s.height_ft < 1000
        and above(-(s.t.vs_fpm or 0), 100)
    )


def _sink_rate(s: Situation) -> bool:
    # The limit tightens towards the ground: 2,000 fpm at 1,000 ft, 1,200 at 200 ft.
    return 30 < s.height_ft < 2_500 and above(-(s.t.vs_fpm or 0), 1_000 + s.height_ft)


def _low_fuel(s: Situation) -> bool:
    if s.t.fuel_kg is None:
        return False
    limits = [v for v in (s.settings.reserve_kg, s.plan_reserve_kg) if v is not None]
    if limits:
        return s.t.fuel_kg < max(limits)
    return s.t.fuel_pct is not None and s.t.fuel_pct < 8


def _arrival_fuel(s: Situation) -> bool:
    minimum = max(s.settings.reserve_kg or 0, s.plan_minimum_kg or 0)
    return (
        s.phase is Phase.CRUISE
        and s.fuel_at_destination_kg is not None
        and s.fuel_at_destination_kg < minimum
    )


def _tod_soon(s: Situation) -> bool:
    return s.phase is Phase.CRUISE and s.tod_min is not None and TOD_NOW_MIN < s.tod_min <= 2


def _tod_now(s: Situation) -> bool:
    return s.phase is Phase.CRUISE and s.tod_min is not None and -5 < s.tod_min <= TOD_NOW_MIN


@dataclass(frozen=True, slots=True)
class Rule:
    """An alert raised when a condition holds.

    Attributes:
        id: Key in the settings.
        label: Name in the settings page.
        level: See ``Alert``.
        text: Shown on screen.
        say: Spoken.
        active: The condition.
        hold_s: How long the condition must last first.
        repeat_s: Repeat while it lasts; 0 means say it once.
        airborne: True for in the air only, False for on the ground only.
    """

    id: str
    label: str
    level: str
    text: str
    say: str
    active: Callable[[Situation], bool]
    hold_s: float = 0.0
    repeat_s: float = 0.0
    airborne: bool = True


# One rule per block, kept compact so the table can be read at a glance.
RULES = (
    Rule("stall", "Stall", "warning", "Stall", "Stall, stall",
         lambda s: bool(s.t.stall_warning) and s.height_ft > 20, 0.3, 4),
    Rule("sink_rate", "High sink rate near the ground", "warning", "Sink rate",
         "Sink rate, pull up", _sink_rate, 0.5, 4),
    Rule("gear", "Gear not down below 1,000 ft", "warning", "Gear not down", "Too low, gear",
         _gear, 1, 8),
    Rule("overspeed", "Overspeed", "warning", "Overspeed", "Overspeed",
         lambda s: bool(s.t.overspeed_warning), 1, 8),
    Rule("bank", "Excessive bank", "caution", "Bank angle", "Bank angle",
         lambda s: above(abs(s.t.bank_deg or 0), s.settings.bank_limit_deg), 0.5, 5),
    Rule("speed_250", "Over 250 kt below 10,000 ft", "caution", "Over 250 kt below 10,000 ft",
         "Speed. Two fifty below ten thousand",
         lambda s: above(s.t.ias_kt, 255) and above(9_900 - (s.t.alt_msl_ft or 10_000), 0), 4, 45),
    Rule("low_fuel", "Low fuel", "warning", "Low fuel", "Low fuel", _low_fuel, 5, 300),
    Rule("bingo", "Bingo fuel, set for each aircraft", "warning", "Bingo fuel", "Bingo fuel, bingo",
         lambda s: s.t.fuel_kg is not None
         and s.t.fuel_kg < s.settings.bingo_kg.get(s.t.aircraft or "", 0), 2),
    Rule("high_g", "G-force above your limit", "caution", "Over the G limit", "Over G",
         lambda s: above(s.t.g_force, s.settings.g_limit), 0.2, 4),
    Rule("arrival_fuel", "Arriving below reserve fuel", "caution",
         "You will arrive below reserve fuel", "Fuel. Arrival below reserve",
         _arrival_fuel, 60, 600),
    Rule("parking_brake", "Parking brake set while moving", "caution", "Parking brake is set",
         "Parking brake", lambda s: bool(s.t.parking_brake) and above(s.t.gs_kt, 3), 1, 8, False),
    Rule("tod_soon", "Top of descent in 2 minutes", "info", "Top of descent in 2 minutes",
         "Top of descent in two minutes", _tod_soon),
    Rule("tod_now", "Top of descent now", "info", "Top of descent now", "Top of descent now",
         _tod_now),
)  # fmt: skip

# Alerts that are not simple conditions, but can be switched off all the same.
CALLOUTS = {
    "heights": "Height callouts, 1,000 to 10 ft",
    "v_speeds": "V1 and rotate",
    "landing": "Landing result",
    "plan": "New SimBrief plan loaded",
    "arrival_weather": "Arrival weather before the descent",
}

ALERT_LABELS = {**CALLOUTS, **{rule.id: rule.label for rule in RULES}}


class AlertEngine:
    """Tracks which alerts are active and when to repeat them."""

    def __init__(self) -> None:
        self._time = 0.0
        self._since: dict[str, float] = {}
        self._last: dict[str, float] = {}
        self._called: set[int] = set()
        self._height: float | None = None
        self._ias: float | None = None

    def update(self, s: Situation, dt: float) -> list[Alert]:
        """Process a sample and return the alerts to announce now."""
        self._time += dt
        alerts = [
            Alert(rule.id, rule.level, rule.text, rule.say) for rule in RULES if self._due(rule, s)
        ]
        alerts += self._heights(s) + self._v_speeds(s)
        self._height, self._ias = s.height_ft, s.t.ias_kt
        return [a for a in alerts if s.settings.alerts.get(a.id, True)]

    def _due(self, rule: Rule, s: Situation) -> bool:
        if rule.airborne is bool(s.t.on_ground) or not rule.active(s):
            self._since.pop(rule.id, None)
            if rule.repeat_s:
                # One-time alerts stay silent for the rest of this phase instead.
                return False
            if s.phase in (Phase.PARKED, Phase.TAKEOFF):
                self._last.pop(rule.id, None)
            return False
        since = self._since.setdefault(rule.id, self._time)
        if self._time - since < rule.hold_s:
            return False
        last = self._last.get(rule.id)
        if last is not None and (not rule.repeat_s or self._time - last < rule.repeat_s):
            return False
        self._last[rule.id] = self._time
        return True

    def _heights(self, s: Situation) -> list[Alert]:
        if s.height_ft > CALLOUT_REARM_FT or s.phase is Phase.CLIMB:
            self._called.clear()
        if s.t.on_ground or s.phase not in DESCENDING or self._height is None:
            return []
        crossed = [
            h for h in HEIGHT_CALLOUTS if s.height_ft <= h < self._height and h not in self._called
        ]
        if not crossed:
            return []
        self._called.update(crossed)
        # At a high sink rate one sample can cross several; only the lowest is still true.
        height = min(crossed)
        return [Alert("heights", "callout", f"{height:,} ft", f"{height}")]

    def _v_speeds(self, s: Situation) -> list[Alert]:
        if s.phase is not Phase.TAKEOFF or not s.t.on_ground:
            return []
        if self._ias is None or s.t.ias_kt is None:
            return []
        return [
            Alert("v_speeds", "callout", text, say)
            for speed, text, say in ((s.speeds.v1, "V1", "V 1"), (s.speeds.vr, "Rotate", "Rotate"))
            if speed is not None and self._ias < speed <= s.t.ias_kt
        ]
