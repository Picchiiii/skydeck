"""WebSocket endpoint that streams live data. docs/API.md lists the messages."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from skydeck import __version__
from skydeck.hub import Client, Hub

router = APIRouter()


async def _send_all(socket: WebSocket, client: Client) -> None:
    while True:
        await socket.send_json(await client.next())


async def _wait_for_close(socket: WebSocket) -> None:
    # Clients have nothing to say yet, but reading is how a disconnect is noticed.
    while True:
        await socket.receive_text()


@router.websocket("/ws")
async def live(socket: WebSocket) -> None:
    """Stream status changes and telemetry to one browser."""
    hub: Hub = socket.app.state.hub
    await socket.accept()
    await socket.send_json(
        {"type": "hello", "data": {"version": __version__, "mock": socket.app.state.mock}}
    )
    client = hub.add_client()
    tasks = [
        asyncio.create_task(_send_all(socket, client)),
        asyncio.create_task(_wait_for_close(socket)),
    ]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        hub.remove_client(client)
        for task in tasks:
            task.cancel()
        # Not gather(): if this handler is cancelled meanwhile, gather() replaces the
        # cancellation with a new one that the server does not recognise as its own.
        await asyncio.wait(tasks)
    for task in tasks:
        error = None if task.cancelled() else task.exception()
        # A vanished client surfaces as one of these; anything else is a bug.
        if error and not isinstance(error, (WebSocketDisconnect, RuntimeError, OSError)):
            raise error
