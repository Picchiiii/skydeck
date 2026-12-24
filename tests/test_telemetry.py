"""Raw simulator values to telemetry snapshot."""

import math

import pytest

from skydeck.sim.telemetry import build_telemetry, wind_components


def test_signs_and_units_are_normalised():
    t = build_telemetry({"pitch": -5.0, "bank": 20.0, "fuel_weight": 1000.0, "gear_extended": 0.5})
    assert t.pitch_deg == 5.0  # nose up
    assert t.bank_deg == -20.0  # left
    assert t.fuel_kg == 453.6
    assert t.gear_pct == 50


def test_missing_and_invalid_values_become_none():
    t = build_telemetry({"ias": math.nan, "title": ""})
    assert t.ias_kt is None
    assert t.aircraft is None
    assert t.on_ground is None
    assert t.fuel_pct is None
    assert t.crosswind_kt is None


def test_fuel_percentage():
    assert build_telemetry({"fuel_quantity": 50.0, "fuel_capacity": 200.0}).fuel_pct == 25.0
    assert build_telemetry({"fuel_quantity": 0.0, "fuel_capacity": 0.0}).fuel_pct is None


def test_heading_never_reaches_360():
    assert build_telemetry({"heading_true": 359.99}).hdg_true_deg == 0


def test_enum_autothrust_counts_armed_and_active_as_on():
    assert [build_telemetry({"ap_autothrottle": v}).ap_autothrottle for v in (0.0, 1.0, 2.0)] == [
        False,
        True,
        True,
    ]


@pytest.mark.parametrize(
    ("wind_from", "heading", "head", "cross"),
    [
        (360, 360, 20, 0),
        (180, 360, -20, 0),
        (90, 360, 0, 20),
        (270, 360, 0, -20),
        (10, 350, 18.8, 6.8),
    ],
)
def test_wind_components(wind_from, heading, head, cross):
    assert wind_components(wind_from, 20, heading) == pytest.approx((head, cross), abs=0.05)
