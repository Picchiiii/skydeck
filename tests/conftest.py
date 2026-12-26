"""Settings for all tests."""

import pytest

from skydeck import online
from skydeck.app import mock_plan
from skydeck.flight.geo import Airports
from skydeck.flight.tracker import FlightTracker
from skydeck.pairing import COOKIE
from skydeck.sim.mock import STEP_S, MockFlight, Stage
from skydeck.sim.telemetry import build_telemetry
from skydeck.storage import Storage


@pytest.fixture(scope="session")
def airports():
    """Load the airport database once."""
    return Airports()


@pytest.fixture(scope="session")
def flown(airports):
    """Fly the mock flight once; return storage, messages and tracker."""
    storage, messages = Storage(":memory:"), []
    tracker = FlightTracker(airports, storage, lambda k, d: messages.append((k, d)), mock_plan())
    flight, step = MockFlight(), 0
    while not (flight.stage is Stage.SHUTDOWN and flight.stage_time > 10):
        flight.step(STEP_S)
        step += 1
        if step % 2 == 0:
            tracker.update(build_telemetry(flight.raw()), 2 * STEP_S)
    yield storage, messages, tracker
    storage.close()


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """Keep tests independent of outside services."""

    def refuse(url, service):
        raise online.OnlineError(f"Can't reach {service}. Check your internet connection.")

    def refuse_download(url, target, max_bytes, progress=None):
        raise online.OnlineError("The download stopped. Check your internet connection.")

    monkeypatch.setattr(online, "_fetch", refuse)
    monkeypatch.setattr(online, "download", refuse_download)


def connect_device(client):
    """Let a test client scan the code, and return it."""
    pairing = client.app.state.pairing
    client.cookies.set(COOKIE, pairing.claim(pairing.key, "Test phone"))
    return client
