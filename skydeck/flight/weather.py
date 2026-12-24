"""Decodes airport weather into plain language."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from skydeck.sim.telemetry import wind_components
from skydeck.units import Units

KM_PER_MILE = 1.609344
# Countries that report visibility in statute miles, by ICAO prefix.
MILE_PREFIXES = ("K", "C", "PA", "PH", "TJ")

INTENSITY = {"-": "light ", "+": "heavy ", "": ""}
DESCRIPTORS = {
    "MI": "shallow ", "PR": "partial ", "BC": "patches of ", "DR": "low drifting ",
    "BL": "blowing ", "FZ": "freezing ",
}  # fmt: skip
PHENOMENA = {
    "DZ": "drizzle", "RA": "rain", "SN": "snow", "SG": "snow grains", "IC": "ice crystals",
    "PL": "ice pellets", "GR": "hail", "GS": "small hail", "UP": "precipitation", "BR": "mist",
    "FG": "fog", "FU": "smoke", "VA": "volcanic ash", "DU": "dust", "SA": "sand", "HZ": "haze",
    "PO": "dust whirls", "SQ": "squalls", "FC": "funnel cloud", "SS": "sandstorm",
    "DS": "dust storm", "PY": "spray",
}  # fmt: skip
CLOUDS = {"FEW": "few clouds", "SCT": "scattered clouds", "BKN": "broken clouds", "OVC": "overcast"}
WEATHER_CODE = re.compile(r"^(-|\+|)(VC)?(MI|PR|BC|DR|BL|SH|TS|FZ)?((?:[A-Z]{2})*)$")


def decode_phenomenon(code: str) -> str:
    """Decode one weather group, such as ``-SHRA`` into "light rain showers"."""
    if code == "NSW":
        return "no significant weather"
    match = WEATHER_CODE.match(code)
    if not match:
        return code
    intensity, vicinity, descriptor, rest = match.groups()
    names = [PHENOMENA.get(rest[i : i + 2], "") for i in range(0, len(rest), 2)]
    if not all(names) or not (names or descriptor):
        return code
    what = " and ".join(names)
    if descriptor == "TS":
        what = f"thunderstorm with {INTENSITY[intensity]}{what}" if what else "thunderstorm"
    elif descriptor == "SH":
        what = f"{INTENSITY[intensity]}{what} showers" if what else "showers"
    else:
        what = f"{INTENSITY[intensity]}{DESCRIPTORS.get(descriptor or '', '')}{what}"
    return f"{what} nearby" if vicinity else what


def _wind(report: dict[str, Any]) -> str | None:
    direction, speed = report.get("wdir"), report.get("wspd")
    if speed is None:
        return None
    if not speed:
        return "Calm wind"
    gust = f", gusts {report['wgst']} kt" if report.get("wgst") else ""
    if direction in (None, "VRB"):
        return f"Variable wind {speed} kt{gust}"
    return f"Wind {int(direction) or 360:03d}° {speed} kt{gust}"


def visibility_km(report: dict[str, Any]) -> float | None:
    """Return the visibility in km. The service reports miles, or "10+" for good."""
    value = report.get("visib")
    try:
        return float(str(value).rstrip("+")) * KM_PER_MILE
    except ValueError:
        return None


def _visibility(report: dict[str, Any], icao: str) -> str | None:
    km = visibility_km(report)
    if km is None:
        return None
    if "+" in str(report["visib"]) or km >= 9.9:
        return "Good visibility"
    if icao.startswith(MILE_PREFIXES):
        return f"Visibility {km / KM_PER_MILE:g} miles"
    return f"Visibility {km:.1f} km" if km >= 1 else f"Visibility {round(km * 10) * 100} m"


def _weather(report: dict[str, Any]) -> list[str]:
    return [decode_phenomenon(code) for code in (report.get("wxString") or "").split()]


def _clouds(report: dict[str, Any]) -> str | None:
    layers = []
    for layer in report.get("clouds") or []:
        name = CLOUDS.get(layer.get("cover"))
        if name:
            base = f" at {layer['base']:,} ft" if layer.get("base") is not None else ""
            storm = " (thunderclouds)" if layer.get("type") == "CB" else ""
            layers.append(f"{name}{base}{storm}")
    if layers:
        return ", ".join(layers)
    if report.get("vertVis") is not None:
        return "sky not visible"
    return None


def _sentence(parts: list[str | None]) -> str:
    known = [p for p in parts if p]
    return ". ".join(p[0].upper() + p[1:] for p in known) + "." if known else ""


def _describe(report: dict[str, Any], icao: str) -> str:
    return _sentence(
        [_wind(report), _visibility(report, icao), ", ".join(_weather(report)), _clouds(report)]
    )


def runway_wind(report: dict[str, Any], runway: str) -> dict[str, Any] | None:
    """Return head and crosswind for a runway such as ``28`` or ``09L``."""
    number = re.match(r"\d{1,2}", runway)
    direction, speed = report.get("wdir"), report.get("wspd")
    if not number or speed is None or not isinstance(direction, int):
        return None
    head, cross = wind_components(direction, speed, int(number[0]) * 10)
    return {"runway": runway, "headwind_kt": round(head), "crosswind_kt": round(cross)}


def _cautions(report: dict[str, Any], on_runway: dict[str, Any] | None) -> list[str]:
    """List what deserves attention before flying there."""
    found = []
    km = visibility_km(report)
    if km is not None and km < 1.5:
        found.append("Low visibility")
    codes = report.get("wxString") or ""
    if "TS" in codes:
        found.append("Thunderstorm")
    if "FZ" in codes or "SN" in codes:
        found.append("Icing or snow")
    if (report.get("wgst") or 0) >= 25:
        found.append("Strong gusts")
    ceilings = [
        layer["base"]
        for layer in report.get("clouds") or []
        if layer.get("cover") in ("BKN", "OVC") and layer.get("base") is not None
    ]
    if ceilings and min(ceilings) < 500:
        found.append("Low clouds")
    if on_runway and abs(on_runway["crosswind_kt"]) >= 20:
        found.append("Strong crosswind")
    if on_runway and on_runway["headwind_kt"] <= -10:
        found.append(f"Tailwind on runway {on_runway['runway']}")
    return found


def decode_metar(
    report: dict[str, Any], runway: str = "", units: Units | None = None
) -> dict[str, Any]:
    """Convert a METAR from aviationweather.gov.

    Args:
        report: One METAR in the service's JSON format.
        runway: Planned runway, for the wind components.
        units: Units for temperature and pressure.
    """
    units = units or Units()
    icao = report["icaoId"]
    temperature, dew, pressure = report.get("temp"), report.get("dewp"), report.get("altim")
    on_runway = runway_wind(report, runway)
    return {
        "raw": report.get("rawOb", ""),
        "observed_at": report.get("obsTime"),
        "text": _describe(report, icao),
        "temperature": None
        if temperature is None
        else units.temperature_text(temperature)
        + ("" if dew is None else f", dew point {units.temperature_text(dew)}"),
        "qnh": None if pressure is None else units.pressure_text(pressure),
        "category": report.get("fltCat"),
        "runway_wind": on_runway,
        "cautions": _cautions(report, on_runway),
    }


def _digits(text: str) -> str:
    return " ".join(text)


def spoken_weather(report: dict[str, Any], place: str, units: Units | None = None) -> str:
    """Word a METAR for speech, digit by digit where pilots do so."""
    direction, speed = report.get("wdir"), report.get("wspd")
    parts = [f"Arrival weather for {place}"]
    if speed:
        where = _digits(f"{direction or 360:03d}") if isinstance(direction, int) else "variable"
        gust = f", gusting {report['wgst']}" if report.get("wgst") else ""
        parts.append(f"Wind {where} at {speed} knots{gust}")
    elif speed == 0:
        parts.append("Wind calm")
    visibility = _visibility(report, report["icaoId"])
    if visibility:
        parts.append(re.sub(r"(\d) m$", r"\1 meters", visibility.replace(" km", " kilometers")))
    parts += _weather(report)
    if report.get("altim") is not None:
        parts.append((units or Units()).pressure_speech(report["altim"]))
    return ". ".join(parts) + "."


CHANGES = {"TEMPO": "At times", "BECMG": "Changing to", "FM": "From then", "PROB": "Possibly"}


def decode_taf(report: dict[str, Any], arrival: int | None = None) -> dict[str, Any]:
    """Convert a TAF from aviationweather.gov.

    Args:
        report: One TAF in the service's JSON format.
        arrival: Expected arrival as Unix time; matching periods are marked.
    """
    icao = report["icaoId"]
    periods = []
    main: dict[str, Any] = {}
    for forecast in report.get("fcsts") or []:
        change = forecast.get("fcstChange")
        chance = forecast.get("probability")
        temporary = change == "TEMPO" or bool(chance)
        values = {k: v for k, v in forecast.items() if v not in (None, [], "")}
        if not temporary:
            # A change group lists only what changes; the rest stays as it was.
            # "FM" starts a complete new forecast.
            given = {k: values[k] for k in values if k in FORECAST_FIELDS}
            if change == "FM":
                main = {}
            elif "wspd" in given:
                main = {k: v for k, v in main.items() if k != "wgst"}
            main = {**main, **given}
            values = main
        start, end = forecast.get("timeFrom"), forecast.get("timeTo")
        label = CHANGES.get(change or "", "")
        if chance:
            label = f"{chance}% chance"
        at_arrival = arrival is not None and None not in (start, end) and start <= arrival < end
        periods.append(
            {
                "from": start,
                "to": end,
                "label": label,
                "text": _describe(values, icao),
                "at_arrival": at_arrival,
                "cautions": _cautions(values, None) if at_arrival else [],
            }
        )
    return {"raw": report.get("rawTAF", ""), "periods": periods}


FORECAST_FIELDS = ("wdir", "wspd", "wgst", "visib", "wxString", "clouds", "vertVis")


def now() -> int:
    """Return the current Unix time."""
    return int(datetime.now(UTC).timestamp())
