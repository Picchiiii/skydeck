"""Shared test helpers."""

from skydeck.sim.telemetry import build_telemetry

CRUISING = {
    "title": "Test Jet",
    "latitude": 47.0,
    "longitude": 8.0,
    "altitude_msl": 20_000.0,
    "altitude_agl": 19_000.0,
    "on_ground": 0.0,
    "ias": 240.0,
    "ground_speed": 300.0,
    "vertical_speed": 0.0,
    "heading_true": 90.0,
    "bank": 0.0,
    "pitch": 0.0,
    "g_force": 1.0,
    "gear_retractable": 1.0,
    "gear_handle": 0.0,
    "flaps_index": 0.0,
    "flaps_positions": 4.0,
    "parking_brake": 0.0,
    "engine_running": 1.0,
    "fuel_weight": 10_000.0,
    "fuel_quantity": 1_500.0,
    "fuel_capacity": 3_000.0,
}


def telemetry(**changes):
    """Return a cruise snapshot with some raw values changed."""
    return build_telemetry({**CRUISING, **changes})


class NoStore:
    """A logbook that keeps nothing."""

    def save_flight(self, *_): ...

    def save_landing(self, *_): ...

    def save_recording(self, *_): ...
