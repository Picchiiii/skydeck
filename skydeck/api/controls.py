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

COOKIE = "skydeck_session"
PIN = r"^\d{4,12}$"


def _access(request: Request) -> Access:
    return request.app.state.access


def _on_this_pc(request: Request) -> bool:
    return request.client is not None and is_this_pc(request.client.host)


def _state(request: Request, unlocked: bool | None = None) -> dict[str, Any]:
    access = _access(request)
    if unlocked is None:
        unlocked = access.allows(request.cookies.get(COOKIE))
    return {
        "pin_set": access.pin_set,
        "unlocked": unlocked,
        "can_set_pin": _on_this_pc(request),
        "wait_s": access.wait_s,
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
        COOKIE, token, max_age=SESSION_S, path="/api/controls", httponly=True, samesite="strict"
    )
    return _state(request, True)


@router.post("/lock")
async def lock(request: Request, response: Response) -> dict[str, Any]:
    """Lock this browser again."""
    _access(request).lock(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/api/controls")
    return _state(request, False)


@router.put("/pin")
async def change_pin(request: Request, body: NewPinBody) -> dict[str, Any]:
    """Set, change or remove the PIN. Works only in a browser on this PC."""
    if not _on_this_pc(request):
        raise HTTPException(
            403, f"Set the PIN on the PC itself, at http://localhost:{request.app.state.port}"
        )
    await _access(request).change_pin(body.pin)
    log.info("Controls: PIN %s", "changed" if body.pin else "removed")
    return _state(request)


class CommandBody(BaseModel):
    """Request body for a command."""

    command: str
    value: int | None = None


@router.post("")
async def run(request: Request, body: CommandBody) -> dict[str, str]:
    """Send a command to the simulator."""
    if not _access(request).allows(request.cookies.get(COOKIE)):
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
