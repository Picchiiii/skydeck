"""Guided test in the simulator: which values and controls work in which aircraft.

Mock mode cannot prove that an aircraft reports what it should. This watches a real
flight, ticks off what it sees moving, asks the user about the rest and writes a
report that can be sent to the developer.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from skydeck import __version__
from skydeck.controls import CONTROLS
from skydeck.sim.simvars import AircraftProfile, find_profile, load_events
from skydeck.sim.telemetry import Telemetry

EVALUATE_EVERY_S = 1.0
MAX_AIRCRAFT = 30
FIELDS = [f.name for f in fields(Telemetry) if f.name != "aircraft"]
PRIVATE = {"lat", "lon"}  # Reported as present, without the values.

Answer = Literal["ok", "bad"]


class Seen(BaseModel):
    """What was observed of one telemetry field."""

    low: float
    high: float

    def add(self, value: float) -> None:
        """Take in another value."""
        self.low, self.high = min(self.low, value), max(self.high, value)


class Result(BaseModel):
    """Everything known about one aircraft."""

    tested_at: str = ""
    seen: dict[str, Seen] = {}
    answers: dict[str, Answer] = {}
    notes: dict[str, str] = {}
    controls: dict[str, str] = {}
    problems: list[str] = []


class Results(BaseModel):
    """Results by aircraft title."""

    aircraft: dict[str, Result] = Field(default_factory=dict)


Moved = Callable[[dict[str, Seen]], bool]


def _both(*names: str) -> Moved:
    """Every flag was seen on and off."""
    return lambda seen: all(n in seen and seen[n].low < 0.5 < seen[n].high for n in names)


def _moved(name: str, by: float) -> Moved:
    return lambda seen: name in seen and seen[name].high - seen[name].low >= by


def _above(name: str, value: float) -> Moved:
    return lambda seen: name in seen and seen[name].high > value


@dataclass(frozen=True)
class Step:
    """One thing to test.

    Attributes:
        id: Name in the API and the report.
        group: Part of the flight.
        title: What is tested.
        how: What the user does.
        shown: Names from ``FIELDS`` in format.js to show live.
        moved: Whether the values prove that it works; None if only the user can tell.
    """

    id: str
    group: str
    title: str
    how: str
    shown: tuple[str, ...]
    moved: Moved | None = None


GROUND, AIR, LANDING = "On the ground", "In flight", "After landing"

STEPS = (
    Step("engine", GROUND, "Engine", "Start the first engine.", (), _both("engine_running")),
    Step(
        "brake", GROUND, "Parking brake", "Set it and release it.",
        ("parking_brake",), _both("parking_brake"),
    ),
    Step(
        "flaps", GROUND, "Flaps", "Move the flap lever out and back in.",
        ("flaps",), _moved("flaps_index", 1),
    ),
    Step(
        "lights", GROUND, "Lights",
        "Switch the landing, taxi, strobe, beacon and navigation lights on and off.", (),
        _both("light_landing", "light_taxi", "light_strobe", "light_beacon", "light_nav"),
    ),
    Step(
        "fuel", GROUND, "Fuel", "Compare with the fuel shown in the cockpit.",
        ("fuel_kg", "fuel_pct"),
    ),
    Step(
        "radios", GROUND, "Radios and transponder",
        "Compare the first radio, the first navigation receiver and the transponder code.",
        ("com1", "nav1", "squawk"),
    ),
    Step(
        "heading", GROUND, "Heading", "Compare with the compass or the flight display.",
        ("hdg_mag_deg",),
    ),
    Step(
        "gear", AIR, "Landing gear", "Raise the gear after takeoff and lower it to land.",
        ("gear",), _both("gear_down"),
    ),
    Step(
        "speed", AIR, "Speed and altitude",
        "Compare with the flight display while flying level at the standard setting.",
        ("ias_kt", "alt_msl_ft", "vs_fpm"),
    ),
    Step(
        "attitude", AIR, "Pitch and bank",
        "In a climbing left turn, pitch must show plus and bank must show L.",
        ("pitch_deg", "bank_deg"),
    ),
    Step(
        "autopilot", AIR, "Autopilot", "Switch the autopilot on, and later off.", (),
        _both("ap_master"),
    ),
    Step(
        "autothrottle", AIR, "Autothrottle",
        "Switch it on and off. Answer Works if the aircraft has none.", (),
        _both("ap_autothrottle"),
    ),
    Step(
        "ap_modes", AIR, "Autopilot modes",
        "Use heading mode, then follow the route. The green labels in the Flight view must match.",
        (), _both("ap_heading", "ap_nav"),
    ),
    Step(
        "ap_heading", AIR, "Selected heading", "Turn the heading knob by 20° or more.", (),
        _moved("ap_heading_target_deg", 10),
    ),
    Step(
        "ap_altitude", AIR, "Selected altitude", "Turn the altitude knob by 1,000 ft or more.",
        ("ap_altitude_target_ft",), _moved("ap_altitude_target_ft", 900),
    ),
    Step(
        "ap_speed", AIR, "Selected speed", "Turn the speed knob by 10 kt or more.",
        ("ap_speed_target_kt",), _moved("ap_speed_target_kt", 8),
    ),
    Step(
        "wind", AIR, "Wind", "Compare with the wind on the navigation display, if there is one.",
        ("wind", "wind_components"),
    ),
    Step(
        "touchdown", LANDING, "Touchdown rate from the simulator", "Land once.", (),
        _above("touchdown_fpm", 0),
    ),
    Step(
        "landing", LANDING, "Landing result",
        "Does the touchdown rate on the landing card fit how the landing felt?", (),
    ),
    Step(
        "callouts", LANDING, "Height callouts",
        "With voice on, did SkyDeck call the heights at the right moment?", (),
    ),
)  # fmt: skip
STEP_IDS = {step.id for step in STEPS}
CONTROL_RESULTS = {"done": "ok", "unconfirmed": "bad"}


class SimTest:
    """Collects test results, one set per aircraft."""

    def __init__(
        self,
        profiles: Sequence[AircraftProfile],
        emit: Callable[[str, dict[str, Any]], None],
        save: Callable[[Results], None],
        results: Results | None = None,
        mock: bool = False,
    ) -> None:
        """Create the test.

        Args:
            profiles: Aircraft profiles, to name the one in use.
            emit: Sends a message to all browsers.
            save: Stores the results.
            results: Results of earlier runs.
            mock: Whether the flight is simulated; noted in the report.
        """
        self._profiles = list(profiles)
        self._emit = emit
        self._save = save
        self._results = results or Results()
        self._mock = mock
        self._title: str | None = None
        self._since_check = 0.0
        self._last_key: Any = None
        self._events = load_events()

    @property
    def _now(self) -> Result:
        return self._results.aircraft.get(self._title or "", Result())

    def _edit(self) -> Result:
        """Return the stored result of this aircraft, creating it if needed."""
        title = self._title or ""
        results = self._results.aircraft
        if title not in results:
            while len(results) >= MAX_AIRCRAFT:
                results.pop(next(iter(results)))
            results[title] = Result()
        results[title].tested_at = datetime.now(UTC).isoformat(timespec="seconds")
        return results[title]

    def update(self, t: Telemetry, dt: float, problems: Sequence[str] = ()) -> None:
        """Watch a sample.

        Args:
            t: Telemetry.
            dt: Seconds since the previous sample.
            problems: Names that MSFS rejected.
        """
        if not t.aircraft:
            return
        if t.aircraft != self._title:
            self._title = t.aircraft
            if t.aircraft not in self._results.aircraft:
                self._edit()
        result = self._now
        for name in FIELDS:
            value = getattr(t, name)
            if value is None:
                continue
            if name in result.seen:
                result.seen[name].add(float(value))
            else:
                result.seen[name] = Seen(low=float(value), high=float(value))
        result.problems += [p for p in problems if p not in result.problems]
        self._since_check += dt
        if self._since_check >= EVALUATE_EVERY_S:
            self._since_check = 0.0
            self._send()

    def control_result(self, command: str, result: str) -> None:
        """Note what became of a command from the Controls page."""
        if self._title and result in CONTROL_RESULTS:
            self._edit().controls[command] = result
            self._send()

    def answer(self, step: str, answer: Answer | None, note: str = "") -> None:
        """Store the user's judgement.

        Raises:
            KeyError: If there is no such step.
            ValueError: If no aircraft is loaded.
        """
        if step not in STEP_IDS:
            raise KeyError(step)
        if self._title is None:
            raise ValueError("Load an aircraft in MSFS first.")
        result = self._edit()
        for store, value in ((result.answers, answer), (result.notes, note.strip())):
            if value:
                store[step] = value
            else:
                store.pop(step, None)
        self._send()

    def reset(self) -> None:
        """Forget the results of the current aircraft."""
        if self._title is not None:
            self._results.aircraft.pop(self._title, None)
            self._edit()
        self._send()

    @staticmethod
    def _state(step: Step, result: Result) -> str:
        """Return ``ok``, ``bad`` or ``open``. The user's answer beats the observation."""
        if step.id in result.answers:
            return result.answers[step.id]
        return "ok" if step.moved and step.moved(result.seen) else "open"

    def snapshot(self) -> dict[str, Any]:
        """Return the message for browsers."""
        result = self._now
        steps = [
            {
                "id": step.id,
                "group": step.group,
                "title": step.title,
                "how": step.how,
                "shown": list(step.shown),
                "auto": step.moved is not None,
                "answered": step.id in result.answers,
                "state": self._state(step, result),
                "note": result.notes.get(step.id, ""),
            }
            for step in STEPS
        ]
        profile = find_profile(self._title or "", self._profiles)
        return {
            "aircraft": self._title,
            "profile": profile.name if profile else None,
            "steps": steps,
            "controls": [
                {
                    "command": command,
                    "label": self._events[command].use,
                    "state": CONTROL_RESULTS.get(result.controls.get(command, ""), "open"),
                }
                for command in CONTROLS
            ],
            "missing": [n for n in FIELDS if n not in result.seen] if self._title else [],
            "problems": list(result.problems),
        }

    def _send(self) -> None:
        shot = self.snapshot()
        if shot != self._last_key:
            self._last_key = shot
            self._emit("simtest", shot)
            self.save()

    def save(self) -> None:
        """Store the results."""
        self._save(self._results.model_copy(deep=True))

    def report(self) -> str:
        """Return all results as plain text, without positions or personal data."""
        lines = [
            f"SkyDeck {__version__} test report",
            "Source: simulated flight, not MSFS" if self._mock else "Source: MSFS",
        ]
        words = {"ok": "works", "bad": "PROBLEM", "open": "not tested"}
        for title, result in self._results.aircraft.items():
            profile = find_profile(title, self._profiles)
            lines += [
                "",
                f"=== {title} ===",
                f"Profile: {profile.name if profile else 'none'}",
                f"Last change: {result.tested_at}",
                "",
                "Checks",
            ]
            for step in STEPS:
                how = ", answered" if step.id in result.answers else ""
                note = f" ({result.notes[step.id]})" if step.id in result.notes else ""
                lines.append(f"  {step.id}: {words[self._state(step, result)]}{how}{note}")
            lines += ["", "Controls"]
            tried = {c: r for c, r in result.controls.items() if c in CONTROLS}
            lines += [f"  {c}: {r}" for c, r in tried.items()] or ["  none tried"]
            lines += ["", "Rejected by MSFS"]
            lines += [f"  {p}" for p in result.problems] or ["  nothing"]
            lines += ["", "Values seen, lowest to highest"]
            for name in FIELDS:
                seen = result.seen.get(name)
                if seen is None:
                    lines.append(f"  {name}: MISSING")
                elif name in PRIVATE:
                    lines.append(f"  {name}: received")
                else:
                    lines.append(f"  {name}: {seen.low:g} to {seen.high:g}")
        if not self._results.aircraft:
            lines += ["", "No aircraft was tested yet."]
        return "\n".join(lines) + "\n"
