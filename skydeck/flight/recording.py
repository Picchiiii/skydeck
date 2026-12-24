"""Records a flight for replay and export."""

from __future__ import annotations

import gzip
import json
from typing import Any

from skydeck.sim.telemetry import Telemetry

Columns = dict[str, list[Any]]

STATIONARY_KT = 1.0

# Telemetry fields to keep, with their decimals. Enough to redraw the flight display.
FIELDS = {
    "lat": 5, "lon": 5, "alt_msl_ft": 0, "alt_agl_ft": 0, "on_ground": 0,
    "ias_kt": 1, "gs_kt": 1, "mach": 3, "vs_fpm": 0, "hdg_mag_deg": 1, "hdg_true_deg": 1,
    "pitch_deg": 1, "bank_deg": 1, "g_force": 2, "gear_retractable": 0, "gear_down": 0,
    "gear_pct": 0, "flaps_index": 0, "flaps_max": 0, "fuel_kg": 0, "fuel_pct": 1,
    "ap_master": 0, "ap_autothrottle": 0, "ap_heading": 0, "ap_nav": 0, "ap_approach": 0,
    "ap_altitude": 0, "ap_altitude_target_ft": 0, "ap_speed_target_kt": 0,
    "wind_dir_deg": 0, "wind_kt": 0, "time_utc_s": 0, "time_local_s": 0,
}  # fmt: skip


def interval_s(height_ft: float, on_ground: bool | None) -> float:
    """Return the time between samples: short where much happens, long in cruise."""
    if on_ground:
        return 1.0
    if height_ft < 500:
        return 0.5
    return 1.0 if height_ft < 3_000 else 5.0


def _rounded(value: Any, digits: int) -> Any:
    if value is None or isinstance(value, bool | int):
        return value
    return round(value, digits) if digits else round(value)


class Recording:
    """Samples of one flight, kept as one list per value because that compresses well."""

    def __init__(self) -> None:
        self.columns: Columns = {name: [] for name in ("t", "height_ft", *FIELDS)}
        self._t = 0.0
        self._due = 0.0

    def add(self, t: Telemetry, height_ft: float, dt: float) -> None:
        """Keep a sample if it is due.

        Args:
            t: Telemetry.
            height_ft: Height of the wheels above the ground.
            dt: Simulator seconds since the previous call.
        """
        self._t += dt
        grounded = self.columns["on_ground"]
        # Touchdown and liftoff are kept exactly.
        changed = bool(grounded) and grounded[-1] != t.on_ground
        if not changed:
            waiting = bool(grounded) and t.on_ground and (t.gs_kt or 0) < STATIONARY_KT
            if waiting or self._t < self._due:
                return
        self._due = self._t + interval_s(height_ft, t.on_ground)
        self.columns["t"].append(round(self._t, 1))
        self.columns["height_ft"].append(round(height_ft))
        for name, digits in FIELDS.items():
            self.columns[name].append(_rounded(getattr(t, name), digits))

    def copy(self) -> Columns:
        """Return the samples so far, safe to use on another thread."""
        return {name: list(values) for name, values in self.columns.items()}


def pack(columns: Columns) -> bytes:
    """Return the samples as compressed JSON, ready to send to a browser."""
    return gzip.compress(json.dumps(columns, separators=(",", ":")).encode(), 6, mtime=0)


def unpack(data: bytes) -> Columns:
    """Reverse ``pack``."""
    return json.loads(gzip.decompress(data))
