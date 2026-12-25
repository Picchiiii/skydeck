"""When the co-pilot speaks, and when it stays quiet."""

import pytest

from skydeck.flight.alerts import AlertEngine, Situation
from skydeck.flight.phases import Phase
from skydeck.settings import Settings, VSpeeds
from tests.helpers import telemetry


def situation(phase=Phase.CRUISE, height=19_000.0, settings=None, speeds=None, nav=None, **raw):
    return Situation(
        telemetry(altitude_agl=height, **raw),
        phase,
        height,
        settings or Settings(),
        speeds or VSpeeds(),
        **(nav or {}),
    )


def run(engine, s, seconds=1.0):
    return [a.id for _ in range(round(seconds * 10)) for a in engine.update(s, 0.1)]


def test_normal_cruise_is_silent():
    assert run(AlertEngine(), situation(), 60) == []


@pytest.mark.parametrize(
    ("expected", "s"),
    [
        ("stall", situation(stall_warning=1.0)),
        ("overspeed", situation(overspeed_warning=1.0)),
        ("bank", situation(bank=40.0)),
        ("bank", situation(bank=-40.0)),
        ("speed_250", situation(altitude_msl=8_000.0, ias=280.0)),
        ("gear", situation(Phase.APPROACH, 800.0, vertical_speed=-700.0)),
        ("sink_rate", situation(Phase.APPROACH, 900.0, vertical_speed=-2_500.0, gear_handle=1.0)),
        ("low_fuel", situation(settings=Settings(reserve_kg=6_000))),
        ("low_fuel", situation(fuel_quantity=100.0)),
        ("bingo", situation(settings=Settings(bingo_kg={"Test Jet": 5_000}))),
        ("high_g", situation(g_force=7.5)),
        ("high_g", situation(g_force=3.0, settings=Settings(g_limit=2.5))),
        (
            "arrival_fuel",
            situation(settings=Settings(reserve_kg=900), nav={"fuel_at_destination_kg": 500.0}),
        ),
        (
            "parking_brake",
            situation(Phase.TAXI, 0.0, on_ground=1.0, parking_brake=1.0, ground_speed=8.0),
        ),
        ("tod_soon", situation(nav={"tod_min": 1.9})),
        ("tod_now", situation(nav={"tod_min": 0.1})),
    ],
)
def test_alert_is_raised_and_can_be_switched_off(expected, s):
    assert run(AlertEngine(), s, 62)[0] == expected
    off = Settings(**{**s.settings.model_dump(), "alerts": {expected: False}})
    muted = Situation(s.t, s.phase, s.height_ft, off, s.speeds, s.tod_min, s.fuel_at_destination_kg)
    assert run(AlertEngine(), muted, 62) == []


@pytest.mark.parametrize(
    "s",
    [
        situation(Phase.CLIMB, 800.0, vertical_speed=2_000.0),  # gear up after takeoff
        situation(Phase.APPROACH, 800.0, vertical_speed=-700.0, gear_retractable=0.0),
        situation(altitude_msl=10_500.0, ias=300.0),
        situation(bank=30.0),
        situation(Phase.PARKED, 0.0, on_ground=1.0, parking_brake=1.0, ground_speed=0.0),
        situation(Phase.LANDED, 0.0, on_ground=1.0, stall_warning=1.0),
    ],
)
def test_normal_situations_are_silent(s):
    assert run(AlertEngine(), s, 30) == []


def test_short_spikes_are_ignored_and_warnings_repeat():
    engine, banked = AlertEngine(), situation(bank=40.0)
    assert run(engine, banked, 0.3) == []
    assert run(engine, situation(), 1) == []
    assert len(run(engine, banked, 12)) == 3


def test_top_of_descent_is_said_once():
    engine = AlertEngine()
    said = []
    for tenth in range(40, -20, -1):
        said += run(engine, situation(nav={"tod_min": tenth / 10}), 1)
    assert said == ["tod_soon", "tod_now"]


def descend(engine, heights, phase=Phase.APPROACH):
    said = []
    for h in heights:
        s = situation(phase, float(h), vertical_speed=-600.0, gear_handle=1.0)
        said += [a.say for a in engine.update(s, 0.1) if a.id == "heights"]
    return said


def test_height_callouts():
    engine = AlertEngine()
    expected = ["1000", "500", "100", "50", "40", "30", "20", "10"]
    assert descend(engine, range(1_100, 0, -5)) == expected
    assert descend(engine, [60, 45]) == []  # floating does not repeat them
    descend(engine, [1_300], Phase.CLIMB)
    assert descend(engine, range(1_100, 400, -5)) == ["1000", "500"]


def test_only_the_lowest_height_is_called_when_dropping_fast():
    assert descend(AlertEngine(), [60, 25]) == ["30"]


def test_v_speeds():
    engine, said = AlertEngine(), []
    for ias in range(100, 160, 2):
        s = situation(
            Phase.TAKEOFF, 0.0, speeds=VSpeeds(v1=130, vr=137), on_ground=1.0, ias=float(ias)
        )
        said += [a.say for a in engine.update(s, 0.1)]
    assert said == ["V 1", "Rotate"]
