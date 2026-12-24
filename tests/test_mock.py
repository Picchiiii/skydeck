"""The mock flight has to be believable, because everything is tested with it."""

from itertools import pairwise

import pytest

from skydeck.sim.mock import MOCK_STARTS, STEP_S, MockFlight, Stage, flight_at
from skydeck.sim.telemetry import build_telemetry


@pytest.fixture(scope="module")
def flight():
    """Stages and one snapshot per second of a full flight."""
    mock = MockFlight()
    stages, log, steps = [mock.stage], [], 0
    while mock.stage is not Stage.SHUTDOWN:
        mock.step(STEP_S)
        steps += 1
        assert mock.elapsed < 3600, f"stuck in {mock.stage}"
        if mock.stage is not stages[-1]:
            stages.append(mock.stage)
        if steps % 20 == 0:
            log.append(build_telemetry(mock.raw()))
    return stages, log


def test_goes_through_every_stage_in_order(flight):
    assert flight[0] == list(Stage)


def test_values_stay_realistic(flight):
    for t in flight[1]:
        assert None not in t.to_dict().values()
        assert 0 <= t.ias_kt <= 300
        assert -3200 <= t.vs_fpm <= 2600
        assert 0.7 <= t.g_force <= 1.5
        assert abs(t.bank_deg) <= 25
        assert -5 <= t.pitch_deg <= 16
        assert t.alt_agl_ft >= 0
        assert t.alt_msl_ft > 10_000 or t.ias_kt <= 250.5


def test_position_moves_smoothly(flight):
    log = flight[1]
    for a, b in pairwise(log):
        assert abs(a.lat - b.lat) < 0.003
        assert abs(a.lon - b.lon) < 0.004


def test_lands_softly_with_gear_down(flight):
    log = flight[1]
    last_air = [t for t in log if not t.on_ground][-1]
    assert -300 < last_air.vs_fpm < -50
    assert last_air.gear_down
    assert last_air.flaps_index == 4


@pytest.mark.parametrize("start", MOCK_STARTS)
def test_can_start_anywhere(start):
    assert flight_at(start).raw()
