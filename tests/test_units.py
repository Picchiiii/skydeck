"""Units: conversion, settings and the texts that use them."""

import pytest
from fastapi.testclient import TestClient

from skydeck.app import create_app
from skydeck.flight.tracker import FlightTracker
from skydeck.flight.weather import decode_metar, spoken_weather
from skydeck.settings import Settings, VSpeeds
from skydeck.sim.mock import MockSource
from skydeck.sim.simvars import load_profiles, load_simvars
from skydeck.units import Units
from tests.helpers import NoStore, telemetry

AMERICAN = Units(weight="lb", distance="km", temperature="f", pressure="inhg")
METAR = {"icaoId": "KJFK", "temp": 15, "dewp": -5, "altim": 1013.25, "wspd": 0}


def test_texts():
    assert Units().weight_text(6200.4) == "6,200 kg"
    assert AMERICAN.weight_text(1000) == "2,205 lb"
    assert Units().temperature_text(15) == "15 °C"
    assert [AMERICAN.temperature_text(c) for c in (-40, 0, 15)] == ["-40 °F", "32 °F", "59 °F"]
    assert Units().pressure_text(1013.25) == "1013 hPa (29.92 inHg)"
    assert AMERICAN.pressure_text(1013.25) == "29.92 inHg (1013 hPa)"


def test_weather_uses_the_units():
    report = decode_metar(METAR, "", AMERICAN)
    assert report["temperature"] == "59 °F, dew point 23 °F"
    assert report["qnh"].startswith("29.92 inHg")
    assert spoken_weather(METAR, "New York", AMERICAN).endswith("Altimeter 2 9 9 2.")
    assert spoken_weather(METAR, "New York").endswith("Q N H 1 0 1 3.")


def test_changing_one_unit_keeps_the_others():
    settings = Settings(units=Units(weight="lb")).merged(
        Settings.model_validate({"units": {"pressure": "inhg"}})
    )
    assert settings.units == Units(weight="lb", pressure="inhg")


def test_api_tells_every_device():
    app = create_app(lambda s, st: MockSource(s, st), mock=True)
    with TestClient(app, base_url="http://127.0.0.1:8420", client=("127.0.0.1", 5000)) as client:
        assert client.patch("/api/settings", json={"units": {"weight": "st"}}).status_code == 422
        with client.websocket_connect("ws://127.0.0.1:8420/ws") as socket:

            def next_message(kind):
                for _ in range(200):
                    message = socket.receive_json()
                    if message["type"] == kind:
                        return message["data"]
                raise AssertionError(f"no {kind} message")

            assert next_message("units") == Units().model_dump()
            changed = client.patch("/api/settings", json={"units": {"weight": "lb"}}).json()
            assert changed["units"] == {**Units().model_dump(), "weight": "lb"}
            assert next_message("units")["weight"] == "lb"
            checklist = str(next_message("checklist"))
            assert " lb planned" in checklist and " kg" not in checklist
        # The API itself never changes its units.
        assert "fuel_at_destination_kg" in client.get("/api/copilot").json()


@pytest.fixture
def tracker(airports):
    return FlightTracker(
        airports, NoStore(), lambda *_: None, profiles=load_profiles(load_simvars())
    )


def speeds(tracker, title):
    tracker.update(telemetry(title=title, on_ground=1.0, ground_speed=0.0), 0.1)
    snapshot = tracker.snapshot()
    return snapshot["v_speeds"]["vr"], snapshot["v_speeds_source"]


def test_profile_speeds_are_the_last_resort(tracker):
    title = "Cessna Skyhawk Asobo"
    assert speeds(tracker, "Boeing 747-8i Asobo") == (None, None)
    assert speeds(tracker, title) == (55, "profile")
    tracker.change_settings(Settings(v_speeds={title: VSpeeds(vr=60)}))
    assert speeds(tracker, title) == (60, "settings")
    # Clearing the fields brings the typical speed back.
    tracker.change_settings(Settings(v_speeds={title: VSpeeds()}))
    assert speeds(tracker, title) == (55, "profile")
