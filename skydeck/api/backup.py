"""REST endpoints for backups. docs/API.md describes them with examples."""

from __future__ import annotations

import asyncio
import logging
import shutil
import sqlite3
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from skydeck.access import is_this_pc
from skydeck.backup import DAILY, SUFFIX, Backups
from skydeck.storage import BackupError

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

MAX_BYTES = 500_000_000


def _backups(request: Request) -> Backups:
    return request.app.state.backups


async def _run(request: Request, function: Callable[[], Any]) -> Any:
    return await asyncio.wrap_future(request.app.state.storage.submit(function))


def _on_this_pc(request: Request) -> bool:
    return request.client is not None and is_this_pc(request.client.host)


@router.get("/backups")
async def list_backups(request: Request) -> dict[str, Any]:
    """Return the automatic backups and whether this browser may restore one."""
    backups, here = _backups(request), _on_this_pc(request)
    return {
        "automatic": await _run(request, backups.list),
        "can_restore": here,
        # The path contains the Windows user name, so it stays on the PC.
        "folder": str(backups.folder) if here and backups.folder else None,
    }


@router.get("/backup")
async def download_backup(request: Request) -> FileResponse:
    """Download logbook, roster and settings as one file."""
    folder = Path(tempfile.mkdtemp(prefix="skydeck-"))
    name = f"{DAILY}{date.today().isoformat()}{SUFFIX}"
    try:
        await _run(request, lambda: request.app.state.storage.write_backup(folder / name))
    except (OSError, sqlite3.Error) as error:
        shutil.rmtree(folder, ignore_errors=True)
        log.error("Could not make a backup: %s", error)
        raise HTTPException(500, "Could not make the backup. Is the disk full?") from error
    return FileResponse(
        folder / name,
        media_type="application/octet-stream",
        filename=name,
        background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True),
    )


def _check_restore(request: Request) -> None:
    if not _on_this_pc(request):
        raise HTTPException(403, "Restore a backup on the PC that runs SkyDeck")
    if request.app.state.hub.tracker.in_flight:
        raise HTTPException(409, "Finish your flight first: land, park and set the brake")


async def _restore(request: Request, source: Path) -> dict[str, int]:
    _check_restore(request)  # Again, because an upload takes time.
    try:
        flights = await _run(request, lambda: _backups(request).restore(source))
    except BackupError as error:
        raise HTTPException(422, str(error)) from error
    except (OSError, sqlite3.Error) as error:
        log.error("Could not restore a backup: %s", error)
        raise HTTPException(500, "Could not restore the backup. Nothing was changed.") from error
    await request.app.state.content_replaced()
    return {"flights": flights}


@router.post("/backups/{name}/restore")
async def restore_automatic(request: Request, name: str) -> dict[str, int]:
    """Go back to an automatic backup."""
    _check_restore(request)
    source = await _run(request, lambda: _backups(request).find(name))
    if source is None:
        raise HTTPException(404, "This backup no longer exists")
    return await _restore(request, source)


@router.put("/backup")
async def restore_file(request: Request) -> dict[str, int]:
    """Go back to a downloaded backup, sent as the request body."""
    _check_restore(request)
    with tempfile.TemporaryDirectory(prefix="skydeck-") as folder:
        path, size = Path(folder) / "upload", 0
        with path.open("wb") as file:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "This file is too large for a SkyDeck backup")
                file.write(chunk)
        return await _restore(request, path)
