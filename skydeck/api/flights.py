"""REST endpoints for the roster and for single flights. docs/API.md has examples."""

from __future__ import annotations

import asyncio
import datetime as dt
import random
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints

from skydeck.flight import export
from skydeck.flight.approach import assess_approach
from skydeck.flight.geo import Airport
from skydeck.flight.recording import Columns, unpack
from skydeck.flight.roster import Duty, Roster, destinations, make_duty, plan_legs, to_dict

router = APIRouter(prefix="/api")

MAX_DUTIES = 1_000
MAX_MADE = 100

Callsign = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, max_length=10, pattern=r"^[A-Za-z0-9]*$"
    ),
]
AircraftName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]


# --- Roster ---------------------------------------------------------------------


def _roster(request: Request) -> Roster:
    return request.app.state.hub.tracker.roster


def _airlines(request: Request) -> dict[str, str]:
    return request.app.state.hub.tracker.settings.virtual_airlines


def _airport(request: Request, code: str) -> Airport:
    airport = request.app.state.airports.find(code)
    if airport is None:
        raise HTTPException(404, f"No airport with the code {code.strip().upper()}")
    return airport


def _check_airline(request: Request, code: str) -> None:
    if code and code not in _airlines(request):
        raise HTTPException(422, f"{code} is not one of your virtual airlines")


def _response(request: Request, duties: list[Duty]) -> dict[str, Any]:
    airlines = _airlines(request)
    return {
        "virtual_airlines": airlines,
        "duties": [to_dict(d, request.app.state.airports, airlines) for d in duties],
    }


@router.get("/roster")
async def get_roster(request: Request) -> dict[str, Any]:
    """Return all roster entries by date."""
    return _response(request, _roster(request).sorted())


class DutyBody(BaseModel):
    """Request body for one roster entry."""

    date: dt.date
    virtual_airline: str = ""
    callsign: Callsign = ""
    origin: str
    destination: str
    aircraft: AircraftName = ""


def _add(request: Request, duties: list[Duty]) -> dict[str, Any]:
    roster = _roster(request)
    if len(roster) + len(duties) > MAX_DUTIES:
        raise HTTPException(409, "The roster is full. Remove old flights first.")
    roster.add(duties)
    request.app.state.hub.send_copilot()
    return _response(request, duties)


@router.post("/roster")
async def add_duty(request: Request, body: DutyBody) -> dict[str, Any]:
    """Add a flight to the roster."""
    _check_airline(request, body.virtual_airline)
    origin, destination = _airport(request, body.origin), _airport(request, body.destination)
    if origin == destination:
        raise HTTPException(422, "Departure and destination are the same")
    details = body.model_dump(include={"virtual_airline", "callsign", "aircraft"})
    return _add(request, [make_duty(origin, destination, body.date, **details)])


class MakeBody(BaseModel):
    """Request body for the roster maker."""

    virtual_airline: str = ""
    base: str
    start: dt.date
    days: int = Field(5, ge=1, le=31)
    flights_per_day: int = Field(2, ge=1, le=6)
    max_minutes: int = Field(180, ge=45, le=1_000)
    international: bool = False
    aircraft: AircraftName = ""


@router.post("/roster/make")
async def make_roster(request: Request, body: MakeBody) -> dict[str, Any]:
    """Make a chain of flights that starts and ends at the base, and add it."""
    _check_airline(request, body.virtual_airline)
    count = body.days * body.flights_per_day
    if count > MAX_MADE:
        raise HTTPException(422, f"That is {count} flights. The limit is {MAX_MADE} at once.")
    base = _airport(request, body.base)
    choices = destinations(
        request.app.state.airports, body.virtual_airline, base, body.international
    )
    try:
        legs = plan_legs(choices, base, count, body.max_minutes, random.Random())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    details = {"virtual_airline": body.virtual_airline, "aircraft": body.aircraft}
    return _add(
        request,
        [
            make_duty(a, b, body.start + dt.timedelta(days=i // body.flights_per_day), **details)
            for i, (a, b) in enumerate(legs)
        ],
    )


class DutyChange(BaseModel):
    """Request body for marking an entry as flown."""

    done: bool


@router.patch("/roster/{duty_id}")
async def mark_duty(request: Request, duty_id: str, body: DutyChange) -> dict[str, Any]:
    """Mark an entry as flown or not flown."""
    try:
        _roster(request).mark(duty_id, body.done)
    except KeyError as error:
        raise HTTPException(404, "This flight is no longer on the roster") from error
    request.app.state.hub.send_copilot()
    return _response(request, _roster(request).sorted())


class RemoveBody(BaseModel):
    """Request body with the ids of the entries to remove."""

    ids: list[str] = Field(max_length=MAX_DUTIES)


@router.post("/roster/remove")
async def remove_duties(request: Request, body: RemoveBody) -> dict[str, Any]:
    """Remove entries. Ones that are already gone are ignored."""
    for duty_id in body.ids:
        try:
            duty = _roster(request).remove(duty_id)
        except KeyError:
            continue
        if duty.flight_id:
            request.app.state.storage.keep_operation(duty.flight_id, duty.virtual_airline)
    request.app.state.hub.send_copilot()
    return _response(request, _roster(request).sorted())


# --- Flights --------------------------------------------------------------------


async def _read(request: Request, name: str, *args: Any) -> Any:
    method: Callable[..., Any] = getattr(request.app.state.storage, name)
    return await asyncio.wrap_future(request.app.state.storage.submit(lambda: method(*args)))


async def _flight(request: Request, flight_id: str) -> dict[str, Any]:
    flight = await _read(request, "flight", flight_id)
    if flight is None:
        raise HTTPException(404, "This flight is not in the logbook")
    return flight


async def _recording(request: Request, flight_id: str) -> bytes:
    data = await _read(request, "recording", flight_id)
    if data is None:
        raise HTTPException(404, "This flight has no recording")
    return data


@router.get("/flights/{flight_id}")
async def get_flight(request: Request, flight_id: str) -> dict[str, Any]:
    """Return a flight of the logbook with a judgement of its last approach."""
    flight = await _flight(request, flight_id)
    data = await _read(request, "recording", flight_id)
    approach = None
    if data:
        approach = await asyncio.to_thread(lambda: assess_approach(unpack(data)))
    ends = {}
    for end in ("departure", "arrival"):
        airport = request.app.state.airports.find(flight[end]) if flight[end] else None
        ends[f"{end}_city"] = (airport.city or airport.name) if airport else None
    return {**flight, **ends, "approach": approach}


class FlightChange(BaseModel):
    """Request body: an airline code, "" for personal or null for automatic."""

    operation: str | None


@router.patch("/flights/{flight_id}")
async def change_flight(request: Request, flight_id: str, body: FlightChange) -> dict[str, Any]:
    """Choose who a flight counts for."""
    _check_airline(request, body.operation or "")
    await _flight(request, flight_id)
    request.app.state.storage.set_operation(flight_id, body.operation)
    return await _flight(request, flight_id)


@router.get("/flights/{flight_id}/recording")
async def get_recording(request: Request, flight_id: str) -> Response:
    """Return the samples of a flight, one list per value."""
    return Response(
        await _recording(request, flight_id),
        media_type="application/json",
        headers={"Content-Encoding": "gzip"},  # It is stored that way.
    )


async def _export(
    request: Request,
    flight_id: str,
    write: Callable[[dict[str, Any], Columns], str],
    ending: str,
    media_type: str,
) -> Response:
    flight = await _flight(request, flight_id)
    data = await _recording(request, flight_id)
    text = await asyncio.to_thread(lambda: write(flight, unpack(data)))
    name = "-".join(
        ["skydeck", flight["started_at"][:10], flight["departure"] or "", flight["arrival"] or ""]
    ).rstrip("-")
    return Response(
        text,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}.{ending}"'},
    )


@router.get("/flights/{flight_id}/kml")
async def get_kml(request: Request, flight_id: str) -> Response:
    """Download a flight for Google Earth."""
    return await _export(
        request, flight_id, export.to_kml, "kml", "application/vnd.google-earth.kml+xml"
    )


@router.get("/flights/{flight_id}/gpx")
async def get_gpx(request: Request, flight_id: str) -> Response:
    """Download a flight as a GPX track."""
    return await _export(request, flight_id, export.to_gpx, "gpx", "application/gpx+xml")


@router.get("/routes")
async def get_routes(request: Request) -> list[dict[str, Any]]:
    """Return all routes flown, with positions for the map."""
    find = request.app.state.airports.find
    routes = []
    for route in await _read(request, "flown_routes"):
        ends = find(route["departure"]), find(route["arrival"])
        if all(ends):
            routes.append({**route, "path": [[a.lat, a.lon] for a in ends]})
    return routes
