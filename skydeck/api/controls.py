"""REST endpoints for the simulator controls. Every command needs the PIN."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from skydeck.access import SESSION_S, Access, AccessError, is_this_pc
from skydeck.controls import CONTROLS, ControlError

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/controls")

# Cookies ignore the port, so HTTP and HTTPS would overwrite each other's session.
COOKIES = {"http": "skydeck_session", "https": "skydeck_session_https"}
PIN = r"^\d{4,12}$"


def _cookie(request: Request) -> str:
    return COOKIES[request.url.scheme]


def _pc_url(request: Request) -> str:
    return f"http://localhost:{request.app.state.port}"


def _access(request: Request) -> Access:
    return request.app.state.access


def _on_this_pc(request: Request) -> bool:
    return request.client is not None and is_this_pc(request.client.host)


def _state(request: Request, unlocked: bool | None = None) -> dict[str, Any]:
    access = _access(request)
    if unlocked is None:
        unlocked = access.allows(request.cookies.get(_cookie(request)))
    return {
        "pin_set": access.pin_set,
        "unlocked": unlocked,
        "can_set_pin": _on_this_pc(request),
        "wait_s": access.wait_s,
        "pc_url": _pc_url(request),
    }


@router.get("")
async def state(request: Request) -> dict[str, Any]:
    """Return whether this browser may control the simulator."""
    return _state(request)


class PinBody(BaseModel):
    """Request body for entering the PIN."""

    pin: str = Field(pattern=PIN)


class NewPinBody(BaseModel):
    """Request body for setting the PIN, or removing it with null."""

    pin: str | None = Field(pattern=PIN)


@router.post("/unlock")
async def unlock(request: Request, response: Response, body: PinBody) -> dict[str, Any]:
    """Allow this browser to control the simulator."""
    try:
        token = await _access(request).unlock(body.pin)
    except AccessError as error:
        log.warning("Controls: PIN refused for %s", request.client.host)
        headers = {"Retry-After": str(error.wait_s)} if error.wait_s else None
        raise HTTPException(429 if error.wait_s else 403, str(error), headers) from error
    log.info("Controls: unlocked for %s", request.client.host)
    # Scripts cannot read the cookie, and other sites cannot make a browser send it.
    response.set_cookie(
        _cookie(request),
        token,
        max_age=SESSION_S,
        path="/api/controls",
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="strict",
    )
    return _state(request, True)


@router.post("/lock")
async def lock(request: Request, response: Response) -> dict[str, Any]:
    """Lock this browser again."""
    _access(request).lock(request.cookies.get(_cookie(request)))
    response.delete_cookie(_cookie(request), path="/api/controls")
    return _state(request, False)


@router.put("/pin")
async def change_pin(request: Request, body: NewPinBody) -> dict[str, Any]:
    """Set, change or remove the PIN. Works only in a browser on this PC."""
    if not _on_this_pc(request):
        raise HTTPException(403, f"Set the PIN on the PC itself, at {_pc_url(request)}")
    await _access(request).change_pin(body.pin)
    # It was turned on with the old PIN.
    await request.app.state.voice.stop()
    log.info("Controls: PIN %s", "changed" if body.pin else "removed")
    return _state(request)


class VoiceBody(BaseModel):
    """Request body for turning the voice co-pilot on or off."""

    on: bool


@router.put("/voice")
async def switch_voice(request: Request, body: VoiceBody) -> dict[str, Any]:
    """Turn the microphone of the PC on, which needs the PIN, or off."""
    voice = request.app.state.voice
    if not body.on:
        await voice.stop()
        return voice.snapshot()
    if not _access(request).allows(request.cookies.get(_cookie(request))):
        raise HTTPException(401, "Enter the PIN first.")
    try:
        await voice.start()
    except OSError as error:
        raise HTTPException(409, str(error)) from error
    log.info("Controls: voice co-pilot turned on by %s", request.client.host)
    return voice.snapshot()


class CommandBody(BaseModel):
    """Request body for a command."""

    command: str
    value: int | None = None


@router.post("")
async def run(request: Request, body: CommandBody) -> dict[str, str]:
    """Send a command to the simulator."""
    if not _access(request).allows(request.cookies.get(_cookie(request))):
        raise HTTPException(401, "Enter the PIN first.")
    if body.command not in CONTROLS:
        raise HTTPException(404, "Unknown command")
    try:
        result = await request.app.state.controls.run(body.command, body.value)
    except ControlError as error:
        raise HTTPException(409, str(error)) from error
    value = "" if body.value is None else f" {body.value}"
    log.info("Controls: %s%s from %s: %s", body.command, value, request.client.host, result)
    return {"result": result}
