"""Flight phase detection."""

import pytest

from skydeck.flight.phases import Phase, PhaseDetector
from skydeck.sim.mock import STEP_S, MockFlight, Stage
from skydeck.sim.telemetry import build_telemetry
from tests.helpers import telemetry


def ground(speed, **more):
    return telemetry(on_ground=1.0, ground_speed=speed, altitude_agl=0.0, **more)


def air(height, vs, **more):
    return telemetry(altitude_agl=height, vertical_speed=vs, **more)


def run(detector, t, seconds):
    for _ in range(int(seconds * 10)):
        detector.update(t, t.alt_agl_ft, 0.1)
    return detector.phase


def test_full_mock_flight():
    flight, detector, seen = MockFlight(), PhaseDetector(), []
    while not (flight.stage is Stage.SHUTDOWN and flight.stage_time > 5):
        flight.step(STEP_S)
        t = build_telemetry(flight.raw())
        phase = detector.update(t, t.alt_agl_ft, STEP_S)
        if not seen or seen[-1] is not phase:
            seen.append(phase)
    P = Phase
    assert seen == [
        P.PARKED,
        P.TAXI,
        P.TAKEOFF,
        P.CLIMB,
        P.CRUISE,
        P.DESCENT,
        P.APPROACH,
        P.LANDED,
        P.TAXI,
        P.PARKED,
    ]


@pytest.mark.parametrize(
    ("first", "expected"),
    [
        (ground(0), Phase.PARKED),
        (ground(10), Phase.TAXI),
        (air(9000, 1500), Phase.CLIMB),
        (air(9000, 0), Phase.CRUISE),
        (air(9000, -1500), Phase.DESCENT),
    ],
)
def test_can_start_at_any_time(first, expected):
    assert PhaseDetector().update(first, 0, 0.1) is expected


def test_rejected_takeoff_returns_to_taxi():
    detector = PhaseDetector()
    run(detector, ground(10), 1)
    assert run(detector, ground(80), 2) is Phase.TAKEOFF
    assert run(detector, ground(15), 5) is Phase.TAXI


def test_holding_short_is_not_parked():
    detector = PhaseDetector()
    run(detector, ground(10), 1)
    assert run(detector, ground(0), 20) is Phase.TAXI
    assert run(detector, ground(0, parking_brake=1.0), 5) is Phase.PARKED


def test_short_level_off_does_not_end_the_climb():
    detector = PhaseDetector()
    run(detector, air(9000, 2000), 5)
    assert run(detector, air(9000, 0), 15) is Phase.CLIMB
    assert run(detector, air(9000, 0), 60) is Phase.CRUISE


def test_go_around():
    detector = PhaseDetector()
    run(detector, air(5000, -800), 5)
    config = {"gear_handle": 1.0, "flaps_index": 3.0}
    assert run(detector, air(1500, -700, **config), 10) is Phase.APPROACH
    assert run(detector, air(1500, 2000, **config), 15) is Phase.CLIMB


def test_bounce_is_not_a_new_takeoff():
    detector = PhaseDetector()
    run(detector, air(800, -700), 10)
    assert run(detector, ground(120), 1) is Phase.LANDED
    assert run(detector, air(10, 100), 2) is Phase.LANDED
    assert run(detector, air(80, 900), 1) is Phase.TAKEOFF


def test_missing_data_keeps_the_phase():
    detector = PhaseDetector()
    assert detector.update(telemetry(on_ground=float("nan")), 0, 0.1) is None
