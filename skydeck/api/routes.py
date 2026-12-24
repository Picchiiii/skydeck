"""REST endpoints. docs/API.md describes them with examples."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from skydeck import __version__
from skydeck.hub import Hub

router = APIRouter(prefix="/api")


def _hub(request: Request) -> Hub:
    return request.app.state.hub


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
