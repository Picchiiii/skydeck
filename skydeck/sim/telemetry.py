"""Turns raw simulator values into the telemetry snapshot sent to clients.

Both the SimConnect bridge and the mock produce the same raw values (same keys,
same units, same signs), so everything from here on is exercised by mock mode.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

LB_TO_KG = 0.45359237

RawValues = Mapping[str, float | str]


@dataclass(frozen=True, slots=True)
class Telemetry:
    """One moment of flight. Field names carry their units.

    A field is None when the simulator did not provide the value, so the UI can
    show a dash instead of a misleading zero.
    """

    aircraft: str | None
    lat: float | None
    lon: float | None
    alt_msl_ft: float | None
    alt_agl_ft: float | None
    on_ground: bool | None
    ias_kt: float | None
    tas_kt: float | None
    mach: float | None
    gs_kt: float | None
    vs_fpm: float | None
    hdg_mag_deg: float | None
    hdg_true_deg: float | None
    pitch_deg: float | None
    bank_deg: float | None
    g_force: float | None
    touchdown_fpm: float | None
    stall_warning: bool | None
    overspeed_warning: bool | None
    gear_retractable: bool | None
    gear_down: bool | None
    gear_pct: float | None
    flaps_index: int | None
    flaps_max: int | None
    parking_brake: bool | None
    engine_running: bool | None
    ap_master: bool | None
    ap_autothrottle: bool | None
    ap_heading: bool | None
    ap_nav: bool | None
    ap_approach: bool | None
    ap_altitude: bool | None
    ap_heading_target_deg: float | None
    ap_altitude_target_ft: float | None
    ap_speed_target_kt: float | None
    light_landing: bool | None
    light_taxi: bool | None
    light_strobe: bool | None
    light_beacon: bool | None
    light_nav: bool | None
    fuel_kg: float | None
    fuel_pct: float | None
    wind_dir_deg: float | None
    wind_kt: float | None
    headwind_kt: float | None
    crosswind_kt: float | None
    oat_c: float | None
    sim_rate: float | None
    time_utc_s: int | None
    time_local_s: int | None
    com1_active_mhz: float | None
    com1_standby_mhz: float | None
    nav1_active_mhz: float | None
    nav1_standby_mhz: float | None
    squawk: int | None
    aoa_deg: float | None
    afterburner: bool | None
    stall_landing_kt: float | None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready dictionary."""
        return asdict(self)


def wind_components(wind_dir: float, wind_kt: float, heading: float) -> tuple[float, float]:
    """Split the wind relative to the aircraft.

    Args:
        wind_dir: Direction the wind blows from, degrees true.
        wind_kt: Wind speed.
        heading: Aircraft heading, degrees true.

    Returns:
        ``(headwind, crosswind)`` in knots. A negative headwind is a tailwind; a
        positive crosswind comes from the right.
    """
    angle = math.radians(wind_dir - heading)
    return wind_kt * math.cos(angle), wind_kt * math.sin(angle)


def _squawk(coded: int | None) -> int | None:
    """Read a transponder code, in which 0x1200 stands for 1200."""
    if coded is None:
        return None
    digits = f"{coded:x}"
    return int(digits) if re.fullmatch("[0-7]{1,4}", digits) else None


def build_telemetry(raw: RawValues) -> Telemetry:
    """Convert raw SimConnect values into a snapshot.

    Args:
        raw: Values by SimVar key. Missing or non-finite values become None.
    """

    def num(key: str, digits: int = 1, scale: float = 1.0) -> float | None:
        value = raw.get(key)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        # Adding 0.0 turns -0.0 into 0.0, which would otherwise display as "-0".
        return round(value * scale, digits) + 0.0

    def flag(key: str) -> bool | None:
        value = num(key)
        return None if value is None else value > 0.5

    def whole(key: str) -> int | None:
        value = num(key, 0)
        return None if value is None else int(value)

    def compass(key: str) -> float | None:
        value = num(key)
        return None if value is None else value % 360

    quantity, capacity = num("fuel_quantity", 3), num("fuel_capacity", 3)
    fuel_pct = round(100 * quantity / capacity, 1) if quantity is not None and capacity else None

    wind_dir, wind_kt, heading = compass("wind_direction"), num("wind_speed"), num("heading_true")
    headwind = crosswind = None
    if wind_dir is not None and wind_kt is not None and heading is not None:
        head, cross = wind_components(wind_dir, wind_kt, heading)
        headwind, crosswind = round(head, 1) + 0.0, round(cross, 1) + 0.0

    title = raw.get("title")
    return Telemetry(
        aircraft=title if isinstance(title, str) and title else None,
        lat=num("latitude", 6),
        lon=num("longitude", 6),
        alt_msl_ft=num("altitude_msl"),
        alt_agl_ft=num("altitude_agl"),
        on_ground=flag("on_ground"),
        ias_kt=num("ias"),
        tas_kt=num("tas"),
        mach=num("mach", 3),
        gs_kt=num("ground_speed"),
        vs_fpm=num("vertical_speed", 0),
        hdg_mag_deg=compass("heading_magnetic"),
        hdg_true_deg=compass("heading_true"),
        # SimConnect reports nose-up pitch and right bank as negative.
        pitch_deg=num("pitch", 1, -1.0),
        bank_deg=num("bank", 1, -1.0),
        g_force=num("g_force", 2),
        # Reported per second; the sign differs between sources, the size does not.
        touchdown_fpm=None if (rate := num("touchdown_velocity", 0, 60.0)) is None else abs(rate),
        stall_warning=flag("stall_warning"),
        overspeed_warning=flag("overspeed_warning"),
        gear_retractable=flag("gear_retractable"),
        gear_down=flag("gear_handle"),
        gear_pct=num("gear_extended", 0, 100.0),
        flaps_index=whole("flaps_index"),
        flaps_max=whole("flaps_positions"),
        parking_brake=flag("parking_brake"),
        engine_running=flag("engine_running"),
        ap_master=flag("ap_master"),
        ap_autothrottle=flag("ap_autothrottle"),
        ap_heading=flag("ap_heading_hold"),
        ap_nav=flag("ap_nav_hold"),
        ap_approach=flag("ap_approach_hold"),
        ap_altitude=flag("ap_altitude_hold"),
        ap_heading_target_deg=num("ap_heading_target", 0),
        ap_altitude_target_ft=num("ap_altitude_target", 0),
        ap_speed_target_kt=num("ap_speed_target", 0),
        light_landing=flag("light_landing"),
        light_taxi=flag("light_taxi"),
        light_strobe=flag("light_strobe"),
        light_beacon=flag("light_beacon"),
        light_nav=flag("light_nav"),
        fuel_kg=num("fuel_weight", 1, LB_TO_KG),
        fuel_pct=fuel_pct,
        wind_dir_deg=wind_dir,
        wind_kt=wind_kt,
        headwind_kt=headwind,
        crosswind_kt=crosswind,
        oat_c=num("oat"),
        sim_rate=num("sim_rate", 2),
        time_utc_s=whole("time_utc"),
        time_local_s=whole("time_local"),
        com1_active_mhz=num("com1_active", 3),
        com1_standby_mhz=num("com1_standby", 3),
        nav1_active_mhz=num("nav1_active", 3),
        nav1_standby_mhz=num("nav1_standby", 3),
        squawk=_squawk(whole("transponder")),
        aoa_deg=num("angle_of_attack"),
        afterburner=flag("afterburner"),
        stall_landing_kt=num("stall_speed_landing"),
    )
