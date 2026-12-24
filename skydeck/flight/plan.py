"""Flight plans, from SimBrief or entered by hand."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from skydeck.flight.geo import Airport
from skydeck.flight.route import RouteTracker, Waypoint
from skydeck.sim.telemetry import LB_TO_KG

# Shown instead of the code where known. Any other airline works too.
AIRLINES = {
    "ACA": "Air Canada", "AFR": "Air France", "AIC": "Air India", "AXB": "Air India Express",
    "AKJ": "Akasa Air", "BAW": "British Airways", "DAL": "Delta", "DLH": "Lufthansa",
    "ETD": "Etihad", "EZY": "easyJet", "IGO": "IndiGo", "KLM": "KLM", "QFA": "Qantas",
    "QTR": "Qatar Airways", "RYR": "Ryanair", "SEJ": "SpiceJet", "SIA": "Singapore Airlines",
    "SWR": "Swiss", "THY": "Turkish Airlines", "UAE": "Emirates", "UAL": "United",
}  # fmt: skip

# Fixes SimBrief inserts for the profile; they are not navigation points.
PROFILE_FIXES = {"TOC", "TOD"}


class PlanAirport(BaseModel):
    """An airport as used in a plan."""

    icao: str
    name: str = ""
    runway: str = ""
    lat: float
    lon: float
    elevation_ft: float = 0

    def as_airport(self) -> Airport:
        """Convert for navigation, for airports missing from the database."""
        return Airport(self.icao, self.name, "", self.lat, self.lon, self.elevation_ft, "S")


class PlanFuel(BaseModel):
    """Planned fuel in kg."""

    ramp: float
    trip: float
    alternate: float
    reserve: float
    landing: float


class TakeoffData(BaseModel):
    """Takeoff performance for the planned runway."""

    v1: int | None = None
    vr: int | None = None
    v2: int | None = None
    flaps: str = ""
    flex_c: int | None = None


class FlightPlan(BaseModel):
    """A plan, in SkyDeck's units."""

    id: str
    source: str  # "simbrief" or "manual"
    created_at: int  # Unix time
    airline: str = ""
    airline_name: str = ""
    flight_number: str = ""
    callsign: str = ""
    aircraft: str = ""
    registration: str = ""
    origin: PlanAirport
    destination: PlanAirport
    alternate: PlanAirport | None = None
    cruise_ft: int | None = None
    route: str = ""
    distance_nm: float
    ete_min: float | None = None
    departs_at: int | None = None  # Unix time
    passengers: int | None = None
    cost_index: str = ""
    fuel: PlanFuel | None = None
    takeoff: TakeoffData | None = None
    waypoints: list[Waypoint]

    def tracker(self) -> RouteTracker:
        """Return a new progress tracker for the route."""
        return RouteTracker(self.waypoints)


# --- SimBrief -----------------------------------------------------------------


def _text(source: Any, *path: str) -> str:
    """Return a nested value as text; SimBrief uses {} or [] for empty ones."""
    for key in path:
        source = source.get(key) if isinstance(source, dict) else None
    return str(source).strip() if isinstance(source, (str, int, float)) else ""


def _number(source: Any, *path: str) -> float | None:
    try:
        return float(_text(source, *path))
    except ValueError:
        return None


def _whole(source: Any, *path: str) -> int | None:
    value = _number(source, *path)
    return None if value is None else round(value)


def _items(value: Any) -> list[dict[str, Any]]:
    """Return a list for elements that appear once, several times or not at all."""
    items = value if isinstance(value, list) else [value]
    return [item for item in items if isinstance(item, dict) and item]


def _airport(source: Any) -> PlanAirport | None:
    lat, lon = _number(source, "pos_lat"), _number(source, "pos_long")
    icao = _text(source, "icao_code")
    if not icao or lat is None or lon is None:
        return None
    return PlanAirport(
        icao=icao,
        name=_text(source, "name").title(),
        runway=_text(source, "plan_rwy"),
        lat=lat,
        lon=lon,
        elevation_ft=_number(source, "elevation") or 0,
    )


def _speed(entry: Any, name: str) -> int | None:
    value = _whole(entry, name)
    return value if value is not None and 20 <= value <= 250 else None


def _takeoff(ofp: dict[str, Any], runway: str) -> TakeoffData | None:
    """Return performance data, present if runway analysis was enabled."""
    report = ofp.get("tlr")
    takeoff = report.get("takeoff") if isinstance(report, dict) else None
    if not isinstance(takeoff, dict):
        return None
    runway = _text(takeoff, "conditions", "planned_runway") or runway
    for entry in _items(takeoff.get("runway")):
        if _text(entry, "identifier") == runway:
            data = TakeoffData(
                v1=_speed(entry, "speeds_v1"),
                vr=_speed(entry, "speeds_vr"),
                v2=_speed(entry, "speeds_v2"),
                flaps=_text(entry, "flap_setting"),
                flex_c=_whole(entry, "flex_temperature"),
            )
            return data if data.vr else None
    return None


def parse_simbrief(ofp: dict[str, Any]) -> FlightPlan:
    """Convert a SimBrief flight plan.

    Args:
        ofp: Answer of SimBrief's fetch endpoint in JSON.

    Returns:
        The plan, with weights in kg.

    Raises:
        ValueError: If the answer has no usable departure and destination.
    """
    origin, destination = _airport(ofp.get("origin")), _airport(ofp.get("destination"))
    if origin is None or destination is None:
        raise ValueError("SimBrief's answer has no departure or destination")
    alternates = [a for a in map(_airport, _items(ofp.get("alternate"))) if a]

    points = [Waypoint(origin.icao, origin.lat, origin.lon)]
    navlog = ofp.get("navlog")
    for fix in _items(navlog.get("fix") if isinstance(navlog, dict) else navlog):
        ident = _text(fix, "ident")
        lat, lon = _number(fix, "pos_lat"), _number(fix, "pos_long")
        if ident in PROFILE_FIXES or lat is None or lon is None:
            continue
        points.append(
            Waypoint(ident, lat, lon, _whole(fix, "altitude_feet"), _text(fix, "via_airway"))
        )
    if points[-1].ident != destination.icao:
        points.append(Waypoint(destination.icao, destination.lat, destination.lon))

    factor = LB_TO_KG if _text(ofp, "params", "units").lower().startswith("lb") else 1.0

    def fuel(name: str) -> float:
        return round((_number(ofp, "fuel", name) or 0) * factor)

    airline = _text(ofp, "general", "icao_airline").upper()
    number = _text(ofp, "general", "flight_number")
    seconds = _number(ofp, "times", "est_time_enroute")
    distance = _number(ofp, "general", "route_distance")
    created = _whole(ofp, "params", "time_generated") or 0
    return FlightPlan(
        id=_text(ofp, "params", "request_id") or f"simbrief-{created}",
        source="simbrief",
        created_at=created,
        airline=airline,
        airline_name=AIRLINES.get(airline, airline),
        flight_number=number,
        callsign=_text(ofp, "atc", "callsign") or f"{airline}{number}",
        aircraft=_text(ofp, "aircraft", "name") or _text(ofp, "aircraft", "icaocode"),
        registration=_text(ofp, "aircraft", "reg"),
        origin=origin,
        destination=destination,
        alternate=alternates[0] if alternates else None,
        cruise_ft=_whole(ofp, "general", "initial_altitude"),
        route=_text(ofp, "general", "route"),
        distance_nm=distance or RouteTracker(points).total_nm,
        ete_min=seconds / 60 if seconds else None,
        departs_at=_whole(ofp, "times", "sched_out"),
        passengers=_whole(ofp, "general", "passengers"),
        cost_index=_text(ofp, "general", "costindex"),
        fuel=PlanFuel(
            ramp=fuel("plan_ramp"),
            trip=fuel("enroute_burn"),
            alternate=fuel("alternate_burn"),
            reserve=fuel("reserve"),
            landing=fuel("plan_landing"),
        ),
        takeoff=_takeoff(ofp, origin.runway),
        waypoints=points,
    )


# --- Manual entry ---------------------------------------------------------------


def manual_plan(
    origin: Airport, destination: Airport, cruise_ft: int | None = None, aircraft: str = ""
) -> FlightPlan:
    """Create a direct plan between two airports.

    The time is an estimate from a typical speed for the altitude, plus ten
    minutes for climb and approach.
    """
    ends = [
        PlanAirport(icao=a.icao, name=a.name, lat=a.lat, lon=a.lon, elevation_ft=a.elevation_ft)
        for a in (origin, destination)
    ]
    points = [Waypoint(a.icao, a.lat, a.lon) for a in ends]
    distance = RouteTracker(points).total_nm
    speed = 115
    if cruise_ft and cruise_ft >= 12_000:
        speed = 280 if cruise_ft < 25_000 else 450
    return FlightPlan(
        id=f"manual-{uuid.uuid4().hex}",
        source="manual",
        created_at=int(datetime.now(UTC).timestamp()),
        aircraft=aircraft,
        origin=ends[0],
        destination=ends[1],
        cruise_ft=cruise_ft,
        distance_nm=distance,
        ete_min=distance / speed * 60 + 10,
        waypoints=points,
    )
