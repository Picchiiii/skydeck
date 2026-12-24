"""Builds the FastAPI application and connects its parts."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from skydeck import __version__
from skydeck.api import routes, ws
from skydeck.flight.geo import Airports
from skydeck.flight.tracker import FlightTracker
from skydeck.hub import Hub
from skydeck.network import LanOnlyMiddleware
from skydeck.sim.source import SampleCallback, SimSource, StatusCallback
from skydeck.storage import Storage

WEB_DIR = Path(__file__).resolve().parent / "web"

MOCK_DESTINATION = "LSGG"

SourceFactory = Callable[[SampleCallback, StatusCallback], SimSource]


class WebFiles(StaticFiles):
    """Static files that browsers revalidate, so updates show up at once."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Serve a file with caching limited to revalidation."""
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(
    make_source: SourceFactory, *, mock: bool, database: Path | str = ":memory:", port: int = 8420
) -> FastAPI:
    """Create the application.

    Args:
        make_source: Builds the data source from its two callbacks.
        mock: Whether the data is simulated; shown in the UI.
        database: Database file, or ``:memory:`` to keep nothing.
        port: Port the server listens on, for the connection QR code.
    """
    hub = Hub()
    airports = Airports()
    storage = Storage(database)
    hub.tracker = FlightTracker(
        airports, storage, hub.broadcast, MOCK_DESTINATION if mock else None
    )
    hub.tracker.settings = storage.submit(storage.load_settings).result()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        loop = asyncio.get_running_loop()
        # The source runs on its own thread, the hub on the event loop.
        source = make_source(
            lambda raw: loop.call_soon_threadsafe(hub.on_sample, raw),
            lambda status: loop.call_soon_threadsafe(hub.on_status, status),
        )
        source.start()
        yield
        await asyncio.to_thread(source.stop)
        hub.tracker.save_progress()
        await asyncio.to_thread(storage.close)

    app = FastAPI(
        title="SkyDeck",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.hub = hub
    app.state.mock = mock
    app.state.port = port
    app.state.airports = airports
    app.state.storage = storage
    app.add_middleware(LanOnlyMiddleware)
    app.include_router(routes.router)
    app.include_router(ws.router)
    # Last, because it matches every remaining path.
    app.mount("/", WebFiles(directory=WEB_DIR, html=True), name="web")
    return app
