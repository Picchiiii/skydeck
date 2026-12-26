"""REST endpoints for updates of SkyDeck.exe. docs/API.md describes them with examples."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from skydeck.access import is_this_pc
from skydeck.update import UpdateError, Updater

router = APIRouter(prefix="/api/update")


def _updater(request: Request) -> Updater:
    return request.app.state.updater


def _here(request: Request) -> bool:
    return request.client is not None and is_this_pc(request.client.host)


def _only_here(request: Request) -> None:
    # The download and the restart happen on the PC, so only its own browser decides.
    if not _here(request):
        raise HTTPException(403, "Update SkyDeck on the PC that runs it")


@router.get("")
async def update_state(request: Request) -> dict[str, Any]:
    """Return the installed and the newest version, and the state of the download."""
    return _updater(request).snapshot(_here(request))


@router.post("/check")
async def check(request: Request) -> dict[str, Any]:
    """Ask the website for the newest version now."""
    _only_here(request)
    await _updater(request).check()
    return _updater(request).snapshot(True)


@router.post("/download")
async def download(request: Request) -> dict[str, Any]:
    """Download and verify the newest version. Returns when it is done or has failed."""
    _only_here(request)
    try:
        await _updater(request).download()
    except UpdateError as error:
        raise HTTPException(409, str(error)) from error
    return _updater(request).snapshot(True)


@router.post("/restart")
async def restart(request: Request) -> dict[str, Any]:
    """Close SkyDeck and start the downloaded version in its place."""
    _only_here(request)
    if request.app.state.hub.tracker.in_flight:
        raise HTTPException(409, "Finish your flight first: land, park and set the brake")
    stop = getattr(request.app.state, "stop", None)
    if stop is None:
        raise HTTPException(
            409, "SkyDeck cannot restart itself here. Close it and start the new file."
        )
    try:
        # A moment later, so that this answer still reaches the page.
        later = asyncio.get_running_loop().call_later
        _updater(request).restart(sys.argv[1:], lambda: later(0.5, stop))
    except (UpdateError, OSError) as error:
        raise HTTPException(409, str(error)) from error
    return {"restarting": True}


@router.post("/later")
async def later(request: Request) -> dict[str, Any]:
    """Do not offer the newest version again by itself until SkyDeck starts anew."""
    _only_here(request)
    _updater(request).later()
    return _updater(request).snapshot(True)


@router.post("/folder")
async def show_folder(request: Request) -> dict[str, bool]:
    """Show the downloaded file in Explorer."""
    _only_here(request)
    try:
        _updater(request).open_folder()
    except (UpdateError, OSError) as error:
        raise HTTPException(409, str(error)) from error
    return {"shown": True}
