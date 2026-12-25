"""Announcements to the passengers."""

from dataclasses import replace

import pytest

from skydeck.app import mock_plan
from skydeck.flight.cabin import Cabin, Passage, greeting
from skydeck.flight.phases import Phase
from skydeck.flight.tracker import FlightTracker
from skydeck.settings import Settings
from skydeck.sim.mock import STEP_S, MockFlight, Stage
from skydeck.sim.telemetry import build_telemetry
from tests.helpers import NoStore

BASE = Passage(Phase.PARKED, "IndiGo Virtual", "IGO2045", "Mumbai", 0, 118, 36_000, False)


def test_greeting_follows_the_clock_in_the_simulator():
    assert [greeting(h * 3600) for h in (2, 8, 13, 20)] == [
        "Good evening", "Good morning", "Good afternoon", "Good evening",
    ]  # fmt: skip
    assert greeting(None) == "Hello"


def test_welcome_comes_once_and_only_with_a_destination():
    cabin = Cabin()
    assert not any(cabin.update(replace(BASE, destination=""), 10) for _ in range(10))
    made = [a for _ in range(20) if (a := cabin.update(BASE, 10))]
    assert len(made) == 1
    assert "Welcome aboard IndiGo Virtual flight 2 0 4 5 to Mumbai" in made[0].say


def fly(airports, settings, airline="IGO"):
    """Fly the mock flight for an airline; return the titles and texts of the announcements."""
    sent = []
    plan = mock_plan().model_copy(update={"airline": airline, "callsign": f"{airline}2045"})
    tracker = FlightTracker(airports, NoStore(), lambda k, d: sent.append((k, d)))
    tracker.set_plan(plan)
    tracker.change_settings(settings)
    flight = MockFlight()
    parked = build_telemetry(flight.raw())
    for _ in range(60):
        tracker.update(parked, 1.0)
    while not (flight.stage is Stage.SHUTDOWN and flight.stage_time > 30):
        for _ in range(4):
            flight.step(STEP_S)
        tracker.update(build_telemetry(flight.raw()), 4 * STEP_S)
    return [(d["text"], d["say"]) for k, d in sent if k == "alert" and d["id"] == "cabin"]


@pytest.fixture(scope="module")
def indigo(airports):
    return fly(airports, Settings())


def test_a_flight_for_a_virtual_airline(indigo):
    assert [text.removeprefix("Cabin: ") for text, _ in indigo] == [
        "Welcome aboard", "Safety on board", "After takeoff", "From the flight deck", "Descent",
        "Seats for landing", "Welcome to the destination", "Goodbye",
    ]  # fmt: skip
    assert "IndiGo Virtual" in indigo[-1][1] and "Geneva" in indigo[-2][1]
    assert "18,000 feet and expect to arrive in Geneva" in indigo[3][1]


def test_settings_choose_the_flights(airports):
    assert fly(airports, Settings(), "SDK") == []
    assert fly(airports, Settings(cabin="off")) == []
    personal = fly(airports, Settings(cabin="all"), "SDK")
    assert len(personal) == 8 and "flying with us" in personal[-1][1]
