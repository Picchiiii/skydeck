"""Endpoints that connect the one other device."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from skydeck import __version__
from skydeck.pairing import COOKIE, Pairing, device_name

router = APIRouter(prefix="/api/pair")


class Code(BaseModel):
    """What the user scanned or typed."""

    key: str = Field(max_length=20)


@router.get("")
async def who(request: Request) -> dict[str, Any]:
    """Tell a device which PC this is and whether it is connected."""
    state = request.app.state
    connected = state.pairing.admits(request.scope)
    return {
        "name": "SkyDeck",
        "id": state.pc_id,
        "version": __version__,
        "connected": connected,
        "away_url": state.away.snapshot(state.port)["url"] if connected else None,
    }


@router.post("")
async def connect(request: Request, code: Code, response: Response) -> dict[str, bool]:
    """Connect this device and cut off the one before."""
    pairing: Pairing = request.app.state.pairing
    token = pairing.claim(code.key, device_name(request.headers.get("user-agent", "")))
    if token is None:
        raise HTTPException(403, "This code is wrong or was used before. Take the one on your PC.")
    # Until the browser closes. The token itself ends with SkyDeck.
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict")
    return {"connected": True}


@router.delete("")
async def disconnect(request: Request) -> dict[str, bool]:
    """Cut the connected device off, from the PC or from the device itself."""
    pairing: Pairing = request.app.state.pairing
    if not pairing.admits(request.scope):
        raise HTTPException(401, "This device is not connected.")
    pairing.disconnect()
    return {"connected": False}
