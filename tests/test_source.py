"""Polling rate selection."""

from skydeck.sim.source import RATE_NORMAL, RATE_PARKED, RATE_TOUCHDOWN, RatePolicy


def sample(on_ground, agl=0.0, vs=0.0, gs=100.0):
    return {"on_ground": on_ground, "altitude_agl": agl, "vertical_speed": vs, "ground_speed": gs}


def test_rate_follows_the_flight():
    policy = RatePolicy()
    assert policy.rate(sample(1, gs=0), 0) == RATE_PARKED
    assert policy.rate(sample(1), 1) == RATE_NORMAL
    assert policy.rate(sample(0, agl=100, vs=2000), 2) == RATE_NORMAL  # taking off
    assert policy.rate(sample(0, agl=5000, vs=-700), 3) == RATE_NORMAL
    assert policy.rate(sample(0, agl=150, vs=-700), 10) == RATE_TOUCHDOWN
    assert policy.rate(sample(1), 12) == RATE_TOUCHDOWN  # held to catch bounces
    assert policy.rate(sample(1), 16) == RATE_NORMAL


def test_empty_sample_is_safe():
    assert RatePolicy().rate({}, 0) == RATE_PARKED
