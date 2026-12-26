"""REST endpoints. docs/API.md describes them with examples."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from skydeck import __version__
from skydeck.access import is_this_pc
from skydeck.flight.alerts import ALERT_LABELS
from skydeck.flight.checklists import ChecklistRunner, load_library
from skydeck.flight.plan import manual_plan
from skydeck.hub import Hub
from skydeck.network import lan_addresses
from skydeck.online import OnlineError
from skydeck.pairing import pair_link
from skydeck.settings import Settings
from skydeck.standalone import HTTPS_START

router = APIRouter(prefix="/api")


def _hub(request: Request) -> Hub:
    return request.app.state.hub


async def _read(request: Request, name: str) -> Any:
    method: Callable[[], Any] = getattr(request.app.state.storage, name)
    return await asyncio.wrap_future(request.app.state.storage.submit(method))


@router.get("/version")
async def version() -> dict[str, str]:
    """Return the application name and version."""
    return {"name": "SkyDeck", "version": __version__}


@router.get("/status")
async def status(request: Request) -> dict[str, Any]:
    """Return the simulator connection state."""
    hub = _hub(request)
    return {
        "status": hub.status.value,
        "mock": request.app.state.mock,
        "clients": hub.client_count,
    }


@router.get("/telemetry")
async def telemetry(request: Request) -> dict[str, Any]:
    """Return the latest snapshot, or 503 when there is none."""
    latest = _hub(request).telemetry
    if latest is None:
        raise HTTPException(503, "No data from the simulator yet")
    return latest.to_dict()


@router.get("/copilot")
async def copilot(request: Request) -> dict[str, Any]:
    """Return the flight phase, navigation, fuel and advice."""
    return _hub(request).tracker.snapshot()


@router.get("/track")
async def track(request: Request) -> dict[str, Any]:
    """Return the path flown so far as latitude and longitude pairs."""
    return {"points": _hub(request).tracker.track}


@router.get("/airports")
async def airports(request: Request, q: str) -> list[dict[str, Any]]:
    """Search airports by code, city or name."""
    return [asdict(a) for a in request.app.state.airports.search(q)]


class DestinationBody(BaseModel):
    """Request body: an ICAO code, or null to clear the destination."""

    icao: str | None


@router.put("/destination")
async def set_destination(request: Request, body: DestinationBody) -> dict[str, Any]:
    """Change the destination and return the new co-pilot state."""
    airport = None
    if body.icao is not None:
        airport = request.app.state.airports.find(body.icao)
        if airport is None:
            raise HTTPException(404, f"No airport with the code {body.icao.upper()}")
    hub = _hub(request)
    hub.tracker.set_destination(airport)
    hub.send_copilot()
    return hub.tracker.snapshot()


@router.get("/checklist")
async def get_checklist(request: Request) -> dict[str, Any]:
    """Return the checklists of this aircraft, reading changed files first."""
    library = await asyncio.to_thread(load_library, request.app.state.own_checklists)
    checklists = _hub(request).checklists
    checklists.set_library(library)
    return checklists.snapshot()


class ChecklistItemBody(BaseModel):
    """Request body for ticking an item. Lists and items count from 0."""

    id: str
    list: int
    item: int
    done: bool


class ChecklistOpenBody(BaseModel):
    """Request body for opening a list."""

    id: str
    list: int


def _checklists(request: Request, expected: str) -> ChecklistRunner:
    checklists = _hub(request).checklists
    if checklists.id != expected:
        raise HTTPException(409, "The checklist has changed. Try again.")
    return checklists


@router.put("/checklist/item")
async def tick_item(request: Request, body: ChecklistItemBody) -> dict[str, Any]:
    """Tick or clear an item."""
    checklists = _checklists(request, body.id)
    try:
        checklists.tick(body.list, body.item, body.done)
    except IndexError as error:
        raise HTTPException(404, str(error)) from error
    return checklists.snapshot()


@router.put("/checklist/open")
async def open_list(request: Request, body: ChecklistOpenBody) -> dict[str, Any]:
    """Open another list on all devices."""
    checklists = _checklists(request, body.id)
    try:
        checklists.open(body.list)
    except IndexError as error:
        raise HTTPException(404, str(error)) from error
    return checklists.snapshot()


@router.post("/checklist/reset")
async def reset_checklist(request: Request) -> dict[str, Any]:
    """Clear all ticks."""
    checklists = _hub(request).checklists
    checklists.start_over()
    return checklists.snapshot()


@router.get("/plan")
async def get_plan(request: Request) -> dict[str, Any] | None:
    """Return the current flight plan, or null."""
    plan = _hub(request).tracker.plan
    return plan.model_dump() if plan else None


@router.post("/plan/simbrief")
async def import_simbrief(request: Request) -> dict[str, Any]:
    """Import the latest SimBrief plan of the user in the settings."""
    try:
        plan = await request.app.state.dispatcher.import_plan()
    except OnlineError as error:
        raise HTTPException(502, str(error)) from error
    return plan.model_dump()


class ManualPlanBody(BaseModel):
    """Request body for a plan entered by hand."""

    origin: str
    destination: str
    cruise_ft: int | None = Field(None, ge=0, le=60_000)
    aircraft: str = Field("", max_length=60)


@router.put("/plan")
async def set_manual_plan(request: Request, body: ManualPlanBody) -> dict[str, Any]:
    """Create a direct plan between two airports."""
    ends = []
    for code in (body.origin, body.destination):
        airport = request.app.state.airports.find(code)
        if airport is None:
            raise HTTPException(404, f"No airport with the code {code.strip().upper()}")
        ends.append(airport)
    if ends[0] == ends[1]:
        raise HTTPException(422, "Departure and destination are the same")
    plan = manual_plan(*ends, body.cruise_ft, body.aircraft.strip())
    _hub(request).tracker.set_plan(plan)
    request.app.state.plan_changed()
    return plan.model_dump()


@router.delete("/plan")
async def remove_plan(request: Request) -> dict[str, bool]:
    """Remove the current plan."""
    _hub(request).tracker.set_plan(None)
    request.app.state.plan_changed()
    return {"removed": True}


@router.get("/briefing")
async def briefing(request: Request) -> dict[str, Any]:
    """Return the plan with decoded weather for its airports."""
    return await request.app.state.dispatcher.briefing()


def _settings_response(settings: Settings) -> dict[str, Any]:
    alerts = [
        {"id": key, "label": label, "on": settings.alerts.get(key, True)}
        for key, label in ALERT_LABELS.items()
    ]
    return {**settings.model_dump(), "alerts": alerts}


@router.get("/settings")
async def get_settings(request: Request) -> dict[str, Any]:
    """Return the settings, with a label for every alert."""
    return _settings_response(_hub(request).tracker.settings)


@router.patch("/settings")
async def change_settings(request: Request, changes: Settings) -> dict[str, Any]:
    """Change only the settings contained in the request."""
    unknown = changes.alerts.keys() - ALERT_LABELS.keys()
    if unknown:
        raise HTTPException(422, f"Unknown alerts: {', '.join(sorted(unknown))}")
    hub = _hub(request)
    if "away" in changes.model_fields_set and changes.away != hub.tracker.settings.away:
        if not (request.client and is_this_pc(request.client.host)):
            raise HTTPException(403, "Turn this on or off on the PC that runs SkyDeck")
        hub.tracker.change_settings(Settings(away=changes.away))
        await request.app.state.away.refresh()
    if "auto_update" in changes.model_fields_set and not (
        request.client and is_this_pc(request.client.host)
    ):
        raise HTTPException(403, "Change this on the PC that runs SkyDeck")
    hub.tracker.change_settings(changes)
    request.app.state.storage.save_settings(hub.tracker.settings)
    if changes.model_fields_set & {"units"}:
        hub.send_units()  # Before the texts that use them.
    hub.checklists.settings_changed()
    hub.send_copilot()
    return _settings_response(hub.tracker.settings)


@router.get("/logbook")
async def logbook(request: Request) -> dict[str, Any]:
    """Return totals, flights and landings."""
    return await _read(request, "logbook")


@router.get("/career")
async def career(request: Request) -> list[dict[str, Any]]:
    """Return rank, streaks and achievements, over all flights and by airline."""
    return await _read(request, "career")


@router.get("/logbook.csv")
async def logbook_csv(request: Request) -> Response:
    """Return all flights as a CSV download."""
    return Response(
        # The byte order mark makes Excel read accented letters correctly.
        "\ufeff" + await _read(request, "logbook_csv"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="skydeck-logbook.csv"'},
    )


@router.get("/connect")
async def connect(request: Request) -> dict[str, Any]:
    """Return the addresses for other devices, and on the PC the code to connect one.

    The addresses are looked up on every call, because they change when the PC
    switches networks.
    """
    state = request.app.state
    here = request.client is not None and is_this_pc(request.client.host)
    addresses = [state.lan_ip] if state.lan_ip else lan_addresses()
    urls = [f"http://{ip}:{state.port}" for ip in addresses]
    secure = [f"https://{ip}:{state.https_port}" for ip in addresses] if state.https_port else []
    code = None
    if urls and here:
        link = pair_link(urls[0], state.pairing.key)
        image = qrcode.make(link, image_factory=qrcode.image.svg.SvgPathImage, border=2)
        code = {"text": state.pairing.shown_key, "qr_svg": image.to_string(encoding="unicode")}
    return {
        "urls": urls,
        "secure_urls": secure,
        "https_start": HTTPS_START,
        "code": code,
        "device": state.pairing.snapshot(),
        "on_pc": here,
        "version": __version__,
        "away": state.away.snapshot(state.port),
    }


@router.get("/certificate")
async def certificate(request: Request) -> FileResponse:
    """Return the certificate that a device must trust to use HTTPS."""
    path = request.app.state.certificate
    if path is None:
        raise HTTPException(404, "HTTPS is off")
    # Phones offer to install a file of this type. As an attachment, iPhones only save it.
    return FileResponse(
        path,
        media_type="application/x-x509-ca-cert",
        filename="skydeck.crt",
        content_disposition_type="inline",
    )
