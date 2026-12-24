"""Descent and fuel calculations."""

import pytest

from skydeck.flight.planning import (
    BurnMeter,
    descent_distance_nm,
    minutes_to_descent,
    path_deviation_ft,
    required_vs_fpm,
)


def test_three_to_one_rule():
    assert descent_distance_nm(35_000, 5_000) == 90
    assert descent_distance_nm(1_000, 5_000) == 0


def test_minutes_to_descent():
    assert minutes_to_descent(30_000, 0, 150, 480) == pytest.approx(7.5)
    assert minutes_to_descent(30_000, 0, 82, 480) == pytest.approx(-1)
    assert minutes_to_descent(30_000, 0, 150, 0) is None


def test_descent_path():
    assert path_deviation_ft(12_000, 1_000, 30) == pytest.approx(1_000)
    assert path_deviation_ft(9_000, 0, 30) == pytest.approx(-1_000)
    # 10,000 ft over 30 NM at 300 kt is 6 minutes.
    assert required_vs_fpm(11_000, 1_000, 30, 300) == pytest.approx(-1_666.7, abs=0.1)
    assert required_vs_fpm(11_000, 1_000, 0.1, 300) is None


def test_burn_rate_and_total():
    meter = BurnMeter()
    for second in range(200):
        meter.update(5_000 - second, 1)
    assert meter.kg_per_hour == pytest.approx(3_600)
    assert meter.used_kg == pytest.approx(199)


def test_burn_needs_enough_data():
    meter = BurnMeter()
    assert meter.kg_per_hour is None
    meter.update(5_000, 1)
    meter.update(4_999, 1)
    meter.update(None, 1)
    assert meter.kg_per_hour is None


@pytest.mark.parametrize("edited", [8_000, 1_000])
def test_refuelling_is_not_burn(edited):
    meter = BurnMeter()
    for fuel in (5_000, 4_999, edited, edited - 1):
        meter.update(fuel, 1)
    assert meter.used_kg == 2
