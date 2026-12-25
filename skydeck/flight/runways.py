"""Compares the runways of an airport for a landing: wind, length and what is needed.

The landing distance is an estimate from the stall speed, not from the aircraft's
tables. For flight simulation only.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from skydeck.sim.simvars import DATA_DIR
from skydeck.sim.telemetry import wind_components

MS_PER_KT = 0.514444
FT_PER_M = 3.28084
APPROACH_FACTOR = 1.3  # approach speed over stall speed
AIR_FT_PER_KT = 7.5  # from the threshold to touchdown; about 1,000 ft for an airliner
BRAKING_MS2 = {"dry": 2.0, "wet": 1.5, "snow": 1.0}  # medium braking
MARGIN = 1.15
STALL_RANGE_KT = (25, 200)
MAX_TAILWIND_KT = 10
CALM_KT = 4
SHOWN = 4


@dataclass(frozen=True, slots=True)
class RunwayEnd:
    """One landing direction."""

    ident: str
    heading: float  # true if known, else from the runway number
    length_ft: int  # from the threshold to the end
    width_ft: int | None
    hard: bool | None


def _ends(row: dict[str, str]) -> list[RunwayEnd]:
    length, hard = int(row["length_ft"]), {"H": True, "S": False}.get(row["surface"])
    width = int(row["width_ft"]) if row["width_ft"] else None
    ends = []
    for ident, short, turn in ((row["a"], row["short_a"], 0), (row["b"], row["short_b"], 180)):
        if ident:
            by_number = int(ident[:2]) * 10
            heading = (float(row["heading_a"]) + turn) % 360 if row["heading_a"] else by_number
            # A few entries mix up their two ends.
            if abs((heading - by_number + 180) % 360 - 180) > 60:
                heading = by_number
            ends.append(RunwayEnd(ident, heading, length - int(short or 0), width, hard))
    return ends


class Runways:
    """Runways by airport, read when first needed."""

    def __init__(self, path: Path = DATA_DIR / "runways.csv") -> None:
        self._path = path

    @cached_property
    def _by_airport(self) -> dict[str, list[RunwayEnd]]:
        found: dict[str, list[RunwayEnd]] = {}
        with self._path.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                found.setdefault(row["icao"], []).extend(_ends(row))
        return found

    def at(self, icao: str) -> list[RunwayEnd]:
        """Return all landing directions of an airport."""
        return self._by_airport.get(icao, [])


def surface_state(weather: str) -> str:
    """Return ``dry``, ``wet`` or ``snow`` from the weather codes of a METAR."""
    if re.search(r"SN|SG|PL|FZ|IC", weather):
        return "snow"
    return "wet" if re.search(r"RA|DZ|GR|GS|UP", weather) else "dry"


def landing_distance_ft(
    stall_kt: float, headwind_kt: float, elevation_ft: float, state: str
) -> int:
    """Estimate the runway needed from the threshold to a full stop, with a margin."""
    approach = APPROACH_FACTOR * stall_kt
    # True airspeed grows by about 1.65% per 1,000 ft.
    ground = max(20.0, approach * (1 + max(0.0, elevation_ft) * 1.65e-5) - headwind_kt)
    roll = (ground * MS_PER_KT) ** 2 / (2 * BRAKING_MS2[state]) * FT_PER_M
    return round((approach * AIR_FT_PER_KT + roll) * MARGIN / 100) * 100


def compare(
    ends: list[RunwayEnd],
    elevation_ft: float,
    metar: dict[str, Any] | None = None,
    stall_kt: float | None = None,
    planned: str = "",
) -> dict[str, Any]:
    """Rank the runways of an airport.

    Args:
        ends: Landing directions.
        elevation_ft: Of the airport.
        metar: Current report from aviationweather.gov, if there is one.
        stall_kt: Stall speed in landing configuration.
        planned: Runway of the flight plan.

    Returns:
        ``runways``, the best first, and ``state`` of the surface. ``best`` is set on
        one runway if the wind is known, or too weak to matter.
    """
    direction = metar.get("wdir") if metar else None
    speed = metar.get("wspd") if metar else None
    state = surface_state(metar.get("wxString") or "") if metar else "dry"
    low, high = STALL_RANGE_KT
    stall = stall_kt if stall_kt and low <= stall_kt <= high else None
    found = []
    for end in ends:
        head = cross = None
        if speed is not None and isinstance(direction, int):
            head, cross = wind_components(direction, speed, end.heading)
        needed = landing_distance_ft(stall, head or 0.0, elevation_ft, state) if stall else None
        found.append(
            {
                "runway": end.ident,
                "length_ft": end.length_ft,
                "hard": end.hard,
                "headwind_kt": None if head is None else round(head),
                "crosswind_kt": None if cross is None else round(cross),
                "needed_ft": needed,
                "long_enough": None if needed is None else end.length_ft >= needed,
                "planned": end.ident == planned,
                "best": False,
            }
        )

    calm = speed is not None and speed <= CALM_KT
    # Fast aircraft belong on hard runways; for slow ones, grass is as good.
    needs_hard = stall is None or stall > 60

    def order(entry: dict[str, Any]) -> tuple[Any, ...]:
        head = entry["headwind_kt"]
        return (
            entry["long_enough"] is False,
            needs_hard and entry["hard"] is False,
            head is not None and head < -MAX_TAILWIND_KT,
            # Differences of a few knots matter less than the plan and the length.
            0 if calm or head is None else -round(head / 4),
            not entry["planned"],
            -entry["length_ft"],
            entry["runway"],
        )

    found.sort(key=order)
    if found and (calm or (speed is not None and isinstance(direction, int))):
        found[0]["best"] = found[0]["long_enough"] is not False
    shown = found[:SHOWN]
    shown += [entry for entry in found[SHOWN:] if entry["planned"]]
    return {"state": state, "runways": shown}
