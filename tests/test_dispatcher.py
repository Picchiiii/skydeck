"""SimBrief import, automatic briefings and their REST API."""

import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from skydeck.app import MOCK_PLAN, create_app, mock_plan
from skydeck.flight.dispatcher import Dispatcher
from skydeck.flight.geo import Airports
from skydeck.flight.phases import Phase
from skydeck.flight.tracker import FlightTracker
from skydeck.online import OnlineError
from skydeck.settings import Settings
from skydeck.sim.mock import MockSource
from tests.helpers import NoStore, telemetry


class Services:
    """Stands in for SimBrief and aviationweather.gov."""

    def __init__(self):
        self.calls = []
        self.ofp = json.loads(MOCK_PLAN.read_text(encoding="utf-8"))
        self.ofp["params"]["time_generated"] = str(int(time.time()))
        self.status = 200

    async def __call__(self, url, params, service):
        self.calls.append((url, params))
        if "simbrief" in url:
            return self.status, self.ofp
        if url.endswith("taf"):
            return 204, None
        metar = {"icaoId": "LSGG", "wdir": 220, "wspd": 8, "visib": "6+", "altim": 1016}
        return 200, [metar, {**metar, "wspd": 99}, {"icaoId": "OTHER"}]


@pytest.fixture
def setup():
    services, sent = Services(), []

    tracker = FlightTracker(Airports(), NoStore(), lambda *_: None)
    tracker.settings = Settings(simbrief_user="pilot one")
    dispatcher = Dispatcher(
        tracker, lambda: None, lambda kind, data: sent.append(data["say"]), services
    )
    return tracker, dispatcher, services, sent


def park(tracker):
    parked = {"latitude": 47.458, "longitude": 8.548, "on_ground": 1.0, "ground_speed": 0.0}
    tracker.update(telemetry(**parked, parking_brake=1.0, engine_running=0.0), 0.1)
    assert tracker.phase is Phase.PARKED


def test_runways_for_the_landing(setup):
    tracker, dispatcher, _, _ = setup
    assert asyncio.run(dispatcher.best_runway()) is None
    tracker.set_destination(Airports().find("LSGG"))
    park(tracker)
    best = asyncio.run(dispatcher.best_runway())
    assert (best["runway"], best["headwind_kt"], best["crosswind_kt"]) == ("22", 8, -1)
    [station] = asyncio.run(dispatcher.briefing())["weather"]
    assert [r["runway"] for r in station["landing"]["runways"]] == ["22", "04"]


def test_the_voice_names_the_same_runway_as_the_briefing(setup, monkeypatch):
    tracker, dispatcher, _, _ = setup
    plan = mock_plan()
    arrival = plan.destination.model_copy(update={"icao": "LSGG", "runway": "04"})
    tracker.set_plan(plan.model_copy(update={"destination": arrival}))

    async def light_wind(icaos):
        report = {"icaoId": "LSGG", "wdir": "VRB", "wspd": 2, "visib": "6+", "altim": 1016}
        return {icao: {"metar": report} for icao in icaos}

    monkeypatch.setattr(dispatcher, "_reports", light_wind)
    spoken = asyncio.run(dispatcher.best_runway())
    stations = asyncio.run(dispatcher.briefing())["weather"]
    [landing] = [s["landing"] for s in stations if s["role"] == "Destination"]
    assert spoken["runway"] == landing["runways"][0]["runway"] == "04"
    assert spoken["headwind_kt"] is None


def test_import(setup):
    tracker, dispatcher, services, _ = setup
    asyncio.run(dispatcher.import_plan())
    assert tracker.plan.callsign == "SDK101"
    assert tracker.destination.icao == "LSGG"
    assert services.calls[0][1] == {"username": "pilot one", "json": "v2"}
    tracker.settings = Settings(simbrief_user="123456")
    asyncio.run(dispatcher.import_plan())
    assert services.calls[1][1] == {"userid": "123456", "json": "v2"}


def test_import_errors(setup):
    tracker, dispatcher, services, _ = setup
    services.status = 400
    services.ofp = {"fetch": {"status": "Error: Unknown UserID"}}
    with pytest.raises(OnlineError, match="does not know the user pilot one"):
        asyncio.run(dispatcher.import_plan())
    services.status, services.ofp = 200, {"fetch": {}}
    with pytest.raises(OnlineError, match="could not be read"):
        asyncio.run(dispatcher.import_plan())
    tracker.settings = Settings()
    with pytest.raises(OnlineError, match="username"):
        asyncio.run(dispatcher.import_plan())


def test_new_plans_load_only_while_parked(setup):
    tracker, dispatcher, services, sent = setup
    asyncio.run(dispatcher._sync())
    assert not services.calls  # no flight yet
    park(tracker)
    asyncio.run(dispatcher._sync())
    asyncio.run(dispatcher._sync())
    assert len(services.calls) == 1  # not again so soon
    assert sent == ["Flight plan loaded. LSZH to LSGG"]
    tracker.set_plan(None)  # Removed by the user, so it must stay away.
    dispatcher._next_sync = 0
    asyncio.run(dispatcher._sync())
    assert len(services.calls) == 2 and tracker.plan is None


def test_old_plans_are_not_loaded_automatically(setup):
    tracker, dispatcher, services, _ = setup
    services.ofp["params"]["time_generated"] = str(int(time.time()) - 2 * 86_400)
    park(tracker)
    asyncio.run(dispatcher._sync())
    assert tracker.plan is None


def test_briefing(setup):
    tracker, dispatcher, services, _ = setup
    tracker.set_plan(mock_plan())
    result = asyncio.run(dispatcher.briefing())
    assert [s["role"] for s in result["weather"]] == ["Departure", "Destination", "Alternate"]
    assert result["weather"][0]["metar"] is None
    # The newest report comes first.
    assert result["weather"][1]["metar"]["text"].startswith("Wind 220° 8 kt")
    assert services.calls[0][1]["ids"] == "LSZH,LSGG,LFLL"
    asyncio.run(dispatcher.briefing())
    assert len(services.calls) == 2  # METAR and TAF, once


def test_arrival_weather_is_read_once(setup):
    tracker, dispatcher, _, sent = setup
    tracker.set_plan(mock_plan())
    for _ in range(3):
        tracker.update(telemetry(latitude=46.95, longitude=7.45, vertical_speed=-1500.0), 0.1)
    assert tracker.phase is Phase.DESCENT
    asyncio.run(dispatcher._brief_arrival())
    asyncio.run(dispatcher._brief_arrival())
    assert sent == [
        "Arrival weather for Geneva. Wind 2 2 0 at 8 knots. Good visibility. Q N H 1 0 1 6."
    ]


def test_api():
    app = create_app(lambda s, st: MockSource(s, st, start="cruise"), mock=True)
    base = "http://127.0.0.1:8420"
    with TestClient(app, base_url=base, client=("127.0.0.1", 1)) as client:
        assert client.get("/api/plan").json()["callsign"] == "SDK101"
        assert client.delete("/api/plan").status_code == 200
        assert client.get("/api/plan").json() is None
        assert client.get("/api/briefing").json() == {"plan": None, "weather": [], "error": None}

        body = {"origin": "vidp", "destination": "vabb", "cruise_ft": 35_000}
        assert client.put("/api/plan", json=body).json()["origin"]["icao"] == "VIDP"
        assert client.get("/api/copilot").json()["destination"]["icao"] == "VABB"
        briefing = client.get("/api/briefing").json()
        assert briefing["plan"] and "Can't reach" in briefing["error"]
        assert client.put("/api/plan", json={**body, "origin": "ZZZZ"}).status_code == 404
        assert client.put("/api/plan", json={**body, "origin": "VABB"}).status_code == 422

        assert client.post("/api/plan/simbrief").status_code == 502
        assert client.patch("/api/settings", json={"simbrief_user": "a&b=c"}).status_code == 422
