"""Loads the SimVar list and the aircraft profiles from ``skydeck/data``."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from skydeck.settings import VSpeeds

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

STRING_UNIT = "string"


@dataclass(frozen=True, slots=True)
class SimVar:
    """One variable to read from the simulator.

    Attributes:
        key: Name used inside SkyDeck.
        var: SimConnect variable name, or ``L:NAME`` for an aircraft variable.
        unit: Unit SimConnect converts to, or ``string``.
        use: What the value is for.
    """

    key: str
    var: str
    unit: str
    use: str = ""

    @property
    def is_string(self) -> bool:
        """Whether the value is text."""
        return self.unit == STRING_UNIT


@dataclass(frozen=True, slots=True)
class SimEvent:
    """One event to send to the simulator.

    Attributes:
        key: Command inside SkyDeck.
        event: SimConnect event name.
        value: Fixed parameter, or None to use the value of the command.
        use: What the event does.
        form: How the event wants its value: ``hz`` for a value in kHz, ``bcd`` for digits.
    """

    key: str
    event: str
    value: int | None = None
    use: str = ""
    form: str = ""

    def data(self, value: int | None) -> int:
        """Return the number to send for the value of a command."""
        if self.value is not None:
            return self.value
        value = value or 0
        if self.form == "hz":
            return value * 1000
        # 1200 becomes 0x1200: one hexadecimal digit for each digit.
        return int(str(value), 16) if self.form == "bcd" else value


@dataclass(frozen=True, slots=True)
class AircraftProfile:
    """Per-aircraft adjustments, chosen by matching the aircraft title.

    Attributes:
        id: File name without extension.
        name: Name shown in the UI.
        match: Compiled pattern tested against the title.
        priority: Higher wins when several profiles match.
        overrides: Replacement ``(var, unit)`` by SimVar key.
        events: Replacement event names by command.
        v_speeds: Typical takeoff speeds, used when nothing better is known.
    """

    id: str
    name: str
    match: re.Pattern[str]
    priority: int
    overrides: dict[str, tuple[str, str]]
    events: dict[str, str]
    v_speeds: VSpeeds


def load_simvars(path: Path = DATA_DIR / "simvars.toml") -> dict[str, SimVar]:
    """Read the SimVar list.

    Args:
        path: TOML file to read.

    Returns:
        SimVars by key, in file order.

    Raises:
        ValueError: If an entry lacks a required field.
    """
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    result: dict[str, SimVar] = {}
    for key, entry in raw.items():
        missing = {"var", "unit", "use"} - entry.keys()
        if missing:
            raise ValueError(f"{path.name}: [{key}] is missing {', '.join(sorted(missing))}")
        result[key] = SimVar(key, entry["var"], entry["unit"], entry["use"])
    return result


def load_events(path: Path = DATA_DIR / "events.toml") -> dict[str, SimEvent]:
    """Read the event list.

    Args:
        path: TOML file to read.

    Returns:
        Events by command.
    """
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    return {
        key: SimEvent(key, e["event"], e.get("value"), e["use"], e.get("as", ""))
        for key, e in raw.items()
    }


def load_profiles(
    simvars: dict[str, SimVar], directory: Path = DATA_DIR / "aircraft"
) -> list[AircraftProfile]:
    """Read every aircraft profile, highest priority first.

    Args:
        simvars: Known SimVars, used to reject overrides of unknown keys.
        directory: Folder holding ``*.toml`` profiles.

    Returns:
        Profiles in the order they should be tried.

    Raises:
        ValueError: If a profile names a key or command that does not exist, or an
            impossible speed.
    """
    profiles = []
    known_events = load_events().keys()
    for path in sorted(directory.glob("*.toml")):
        raw: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
        overrides = {}
        for key, entry in raw.get("overrides", {}).items():
            if key not in simvars:
                raise ValueError(f"{path.name}: unknown SimVar key '{key}'")
            overrides[key] = (entry["var"], entry.get("unit", simvars[key].unit))
        events = raw.get("events", {})
        if unknown := events.keys() - known_events:
            raise ValueError(f"{path.name}: unknown command '{min(unknown)}'")
        profiles.append(
            AircraftProfile(
                id=path.stem,
                name=raw["name"],
                match=re.compile(raw["match"], re.IGNORECASE),
                priority=raw.get("priority", 0),
                overrides=overrides,
                events=events,
                v_speeds=VSpeeds(**raw.get("v_speeds", {})),
            )
        )
    return sorted(profiles, key=lambda p: -p.priority)


def find_profile(title: str, profiles: list[AircraftProfile]) -> AircraftProfile | None:
    """Return the best profile for an aircraft title, or None."""
    return next((p for p in profiles if p.match.search(title)), None)


def apply_profile(simvars: dict[str, SimVar], profile: AircraftProfile | None) -> list[SimVar]:
    """Return the SimVars to request for an aircraft, with overrides applied."""
    if profile is None:
        return list(simvars.values())
    return [
        replace(v, var=profile.overrides[v.key][0], unit=profile.overrides[v.key][1])
        if v.key in profile.overrides
        else v
        for v in simvars.values()
    ]
