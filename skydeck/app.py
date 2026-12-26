"""Builds the FastAPI application and connects its parts."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from skydeck import __version__
from skydeck.access import Access
from skydeck.api import backup as backup_api
from skydeck.api import controls, flights, pair, routes, ws
from skydeck.api import simtest as simtest_api
from skydeck.api import update as update_api
from skydeck.away import Away
from skydeck.backup import Backups
from skydeck.controls import Controls
from skydeck.flight.checklists import ChecklistRunner, load_library
from skydeck.flight.dispatcher import Dispatcher
from skydeck.flight.geo import Airports
from skydeck.flight.plan import FlightPlan, parse_simbrief
from skydeck.flight.roster import Roster
from skydeck.flight.tracker import FlightTracker
from skydeck.hub import Hub
from skydeck.network import LanOnlyMiddleware
from skydeck.pairing import OneDeviceMiddleware, Pairing
from skydeck.sim.simvars import DATA_DIR, load_profiles, load_simvars
from skydeck.sim.source import SampleCallback, SimSource, StatusCallback
from skydeck.simtest import SimTest
from skydeck.storage import Storage
from skydeck.update import Updater
from skydeck.voice.copilot import StartEngine, VoiceCopilot
from skydeck.voice.engine import start_engine

WEB_DIR = Path(__file__).resolve().parent / "web"

MOCK_PLAN = DATA_DIR / "mock_plan.json"

SourceFactory = Callable[[SampleCallback, StatusCallback], SimSource]


class WebFiles(StaticFiles):
    """Static files that browsers revalidate, so updates show up at once."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Serve a file with caching limited to revalidation."""
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def mock_plan() -> FlightPlan:
    """Return the plan of the simulated flight, stored in SimBrief's format."""
    return parse_simbrief(json.loads(MOCK_PLAN.read_text(encoding="utf-8")))


def create_app(
    make_source: SourceFactory,
    *,
    mock: bool,
    database: Path | str = ":memory:",
    port: int = 8420,
    lan_ip: str | None = None,
    own_checklists: Path | None = None,
    https_port: int | None = None,
    certificate: Path | None = None,
    start_voice: StartEngine = start_engine,
    backups: Path | None = None,
    update_url: str | None = None,
    update_folder: Path | None = None,
    exe: Path | None = None,
) -> FastAPI:
    """Create the application.

    Args:
        make_source: Builds the data source from its two callbacks.
        mock: Whether the data is simulated; shown in the UI.
        database: Database file, or ``:memory:`` to keep nothing.
        port: Port the server listens on, for the connection QR code.
        lan_ip: Address for other devices, if the detected one is wrong.
        own_checklists: Folder with the user's checklist files.
        https_port: Port for HTTPS, or None when it is off.
        certificate: Certificate that devices must trust for HTTPS.
        start_voice: Starts the speech engine; tests pass a fake.
        backups: Folder for automatic backups, or None to make none.
        update_url: Address of ``update.json``, or None to never look for updates.
        update_folder: Folder for downloaded updates when the one of the .exe is read-only.
        exe: The running SkyDeck.exe, or None when SkyDeck runs from source.
    """
    hub = Hub()
    airports = Airports()
    storage = Storage(database)
    roster = Roster(
        storage.submit(storage.load_roster).result(), storage.save_duty, storage.delete_duty
    )
    profiles = load_profiles(load_simvars())
    hub.tracker = FlightTracker(
        airports,
        storage,
        hub.broadcast,
        mock_plan() if mock else None,
        roster,
        profiles,
    )
    tracker = hub.tracker
    tracker.settings = storage.submit(storage.load_settings).result()
    if not mock:
        plan, tracker.finished_plan_id = storage.submit(storage.load_plan).result()
        tracker.set_plan(plan)

    hub.checklists = ChecklistRunner(tracker, load_library(own_checklists), hub.broadcast)

    def plan_changed() -> None:
        if not mock:
            storage.save_plan(tracker.plan, tracker.finished_plan_id)
        hub.send_copilot()

    hub.simtest = SimTest(
        profiles,
        hub.broadcast,
        storage.save_simtest,
        storage.submit(storage.load_simtest).result(),
        mock,
    )
    simulator = Controls(hub)
    simulator.on_result = hub.simtest.control_result
    dispatcher = Dispatcher(tracker, plan_changed, hub.broadcast)
    voice = VoiceCopilot(hub, tracker, hub.checklists, simulator, dispatcher, start_voice)
    hub.voice = voice

    saved = Backups(storage, backups)
    folders = [*([exe.parent] if exe else []), *([update_folder] if update_folder else [])]
    updater = Updater(
        update_url,
        __version__,
        folders,
        lambda: tracker.settings.auto_update,
        exe=exe,
        found=lambda: hub.broadcast("update", {"version": updater.latest.version}),
        busy=lambda: tracker.in_flight,
    )
    away = Away(lambda: tracker.settings.away)
    pairing = Pairing()
    # Also makes every open connection check at once whether it may go on.
    pairing.on_change = lambda: hub.broadcast("device", {"device": pairing.snapshot()})

    async def content_replaced() -> None:
        """Use the restored settings and roster at once."""
        settings = await asyncio.wrap_future(storage.submit(storage.load_settings))
        roster.reload(await asyncio.wrap_future(storage.submit(storage.load_roster)))
        # A backup must not open SkyDeck to other networks by surprise.
        tracker.settings = settings.model_copy(update={"away": tracker.settings.away})
        storage.save_settings(tracker.settings)
        hub.send_units()  # Before the texts that use them.
        hub.checklists.settings_changed()
        hub.send_copilot()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        loop = asyncio.get_running_loop()
        # The source runs on its own thread, the hub on the event loop.
        source = make_source(
            lambda raw: loop.call_soon_threadsafe(hub.on_sample, raw),
            lambda status: loop.call_soon_threadsafe(hub.on_status, status),
        )
        simulator.source = source
        hub.problems = lambda: source.problems
        source.start()
        storage.submit(storage.judge_approaches)
        storage.submit(saved.make_daily)
        jobs = (dispatcher, away, *([updater] if update_url else []))
        background = [asyncio.create_task(job.run()) for job in jobs]
        yield
        for task in background:
            task.cancel()
        await asyncio.gather(voice.stop(), asyncio.to_thread(source.stop))
        tracker.save_progress()
        hub.simtest.save()
        plan_changed()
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
    app.state.lan_ip = lan_ip
    app.state.https_port = https_port
    app.state.certificate = certificate
    app.state.airports = airports
    app.state.storage = storage
    app.state.controls = simulator
    app.state.access = Access(storage.submit(storage.load_pin).result(), storage.save_pin)
    app.state.own_checklists = own_checklists
    app.state.dispatcher = dispatcher
    app.state.simtest = hub.simtest
    app.state.voice = voice
    app.state.backups = saved
    app.state.updater = updater
    app.state.away = away
    app.state.pairing = pairing
    app.state.pc_id = storage.submit(storage.pc_id).result()
    app.state.content_replaced = content_replaced
    app.state.plan_changed = plan_changed
    # The last one added runs first: strangers are turned away before anything else.
    app.add_middleware(OneDeviceMiddleware, pairing=pairing)
    app.add_middleware(LanOnlyMiddleware, away=away)
    app.include_router(pair.router)
    app.include_router(routes.router)
    app.include_router(flights.router)
    app.include_router(controls.router)
    app.include_router(simtest_api.router)
    app.include_router(backup_api.router)
    app.include_router(update_api.router)
    app.include_router(ws.router)
    # Last, because it matches every remaining path.
    app.mount("/", WebFiles(directory=WEB_DIR, html=True), name="web")
    return app
