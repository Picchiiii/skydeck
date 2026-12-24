"""Landing measurement and scoring."""

import pytest

from skydeck.flight.landing import LandingAnalyzer, score_landing
from tests.helpers import telemetry


@pytest.mark.parametrize(
    ("fpm", "score", "label"),
    [
        (0, 100, "Butter"),
        (100, 90, "Butter"),
        (150, 82, "Smooth"),
        (200, 75, "Smooth"),
        (350, 55, "Acceptable"),
        (600, 30, "Firm"),
        (601, 30, "Firm"),
        (800, 15, "Hard"),
        (3000, 0, "Hard"),
    ],
)
def test_score_by_sink_rate(fpm, score, label):
    assert score_landing(fpm, 1.2, 0, 0) == (score, label)
    assert score_landing(-fpm, 1.2, 0, 0) == (score, label)


def test_deductions():
    assert score_landing(100, 1.2, 0, 2)[0] == 74
    assert score_landing(100, 2.0, 0, 0)[0] == 80
    assert score_landing(100, 1.2, -10, 0)[0] == 80


def air(height=5.0, vs=-300.0, velocity=0.0, **more):
    return telemetry(altitude_agl=height, vertical_speed=vs, touchdown_velocity=velocity, **more)


def ground(g=1.0, velocity=0.0):
    return telemetry(
        on_ground=1.0, altitude_agl=0.0, vertical_speed=0.0, g_force=g, touchdown_velocity=velocity
    )


def feed(analyzer, *steps):
    """Feed (sample, seconds) pairs at 10 Hz and return all landings."""
    found = []
    for t, seconds in steps:
        for _ in range(round(seconds * 10)):
            if landing := analyzer.update(t, t.alt_agl_ft, 0.1):
                found.append(landing)
    return found


def test_uses_the_sims_own_measurement():
    [landing] = feed(
        LandingAnalyzer(), (air(bank=-3.0), 20), (ground(1.4, 4.0), 0.5), (ground(1.0, 4.0), 5)
    )
    assert (landing.fpm, landing.g_force, landing.bounces) == (240, 1.4, 0)
    assert landing.bank_deg == 3.0


@pytest.mark.parametrize("stale", [0.0, 5.0])
def test_falls_back_to_vertical_speed(stale):
    [landing] = feed(LandingAnalyzer(), (air(velocity=stale), 20), (ground(1.3, stale), 5))
    assert landing.fpm == 300


def test_bounce_counts_the_hardest_contact():
    [landing] = feed(
        LandingAnalyzer(),
        (air(vs=-200.0), 20),
        (ground(1.2), 0.5),
        (air(vs=-450.0), 1),
        (ground(1.8), 5),
    )
    assert (landing.bounces, landing.fpm, landing.g_force) == (1, 450, 1.8)


def test_touch_and_go_counts_twice():
    landings = feed(
        LandingAnalyzer(),
        (air(), 20),
        (ground(), 2),
        (air(height=100.0, vs=900.0), 20),
        (air(vs=-150.0), 1),
        (ground(), 5),
    )
    assert [x.fpm for x in landings] == [300, 150]


def test_no_landing_without_a_flight():
    assert feed(LandingAnalyzer(), (ground(), 5), (air(), 1), (ground(), 10)) == []
