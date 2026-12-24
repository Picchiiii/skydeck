"""REST endpoints. docs/API.md describes them with examples."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from skydeck import __version__
from skydeck.flight.alerts import ALERT_LABELS
from skydeck.hub import Hub
from skydeck.network import lan_addresses
from skydeck.settings import Settings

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
    hub.tracker.settings = hub.tracker.settings.merged(changes)
    request.app.state.storage.save_settings(hub.tracker.settings)
    hub.send_copilot()
    return _settings_response(hub.tracker.settings)


@router.get("/logbook")
async def logbook(request: Request) -> dict[str, Any]:
    """Return totals, flights and landings."""
    return await _read(request, "logbook")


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
    """Return the addresses for other devices, with a QR code for the first.

    The addresses are looked up on every call, because they change when the PC
    switches networks.
    """
    port = request.app.state.port
    urls = [f"http://{ip}:{port}" for ip in lan_addresses()]
    image = None
    if urls:
        code = qrcode.make(urls[0], image_factory=qrcode.image.svg.SvgPathImage, border=2)
        image = code.to_string(encoding="unicode")
    return {"urls": urls, "qr_svg": image}
