"""Judges from a recording whether the final approach was stable."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from skydeck.flight.recording import Columns

GATES_FT = (1000, 500)
JUDGED_DOWN_TO_FT = 50  # below, the flare begins
MAX_SINK_FPM = 1_000
MAX_BANK_DEG = 15
MAX_EXTRA_KT = 20


def _final_approach(columns: Columns) -> int | None:
    """Return the index of the last sample before the flare of the last landing."""
    heights, grounded = columns["height_ft"], columns["on_ground"]
    landed = False
    for i in range(len(heights) - 1, -1, -1):
        if grounded[i]:
            landed = True
        elif landed and heights[i] >= JUDGED_DOWN_TO_FT:
            return i
    return None


def assess_approach(columns: Columns) -> dict[str, Any] | None:
    """Compare the last approach with common limits for a stable one.

    Values the simulator did not provide, and gear or flaps an aircraft does
    not have, are left out instead of being counted as faults.

    Returns:
        ``stable_from_ft`` (1000, 500 or None) and the single checks, or None
        when there is no landing or it was recorded from below 500 ft only.
    """
    end = _final_approach(columns)
    if end is None:
        return None
    heights = columns["height_ft"]
    spans = {}
    for gate in GATES_FT:
        above = next((i for i in range(end, -1, -1) if heights[i] > gate), None)
        if above is not None and above < end:
            spans[gate] = range(above + 1, end + 1)
    if not spans:
        return None

    def values(name: str, gate: int) -> list[Any]:
        return [columns[name][i] for i in spans[gate] if columns[name][i] is not None]

    final_kt = columns["ias_kt"][end]
    checks = []

    def check(label: str, name: str, passes: Callable[[Any], bool], detail: str) -> None:
        seen = {gate: values(name, gate) for gate in spans}
        if not all(seen.values()):
            return
        good = [gate for gate, found in seen.items() if all(map(passes, found))]
        lowest = seen[min(spans)]
        text = detail.format(
            sink=max(0, -min(lowest)), bank=max(map(abs, lowest)), high=max(lowest), final=final_kt
        )
        checks.append({"label": label, "ok_from_ft": max(good, default=None), "detail": text})

    if columns["gear_retractable"][end] is not False:
        check("Gear down", "gear_down", bool, "")
    if columns["flaps_max"][end]:
        check("Flaps set", "flaps_index", bool, "")
    check("Sink rate", "vs_fpm", lambda v: -v <= MAX_SINK_FPM, "Up to {sink:,.0f} ft/min")
    check("Bank angle", "bank_deg", lambda v: abs(v) <= MAX_BANK_DEG, "Up to {bank:.0f}°")
    if final_kt is not None:
        check(
            "Speed",
            "ias_kt",
            lambda v: v <= final_kt + MAX_EXTRA_KT,
            "Up to {high:.0f} kt, {final:.0f} kt at 50 ft",
        )
    if not checks:
        return None
    gates = [c["ok_from_ft"] for c in checks]
    return {"stable_from_ft": None if None in gates else min(gates), "checks": checks}
