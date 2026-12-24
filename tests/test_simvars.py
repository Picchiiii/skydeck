"""SimVar list and aircraft profiles."""

import inspect
import re

import pytest

from skydeck.sim import telemetry
from skydeck.sim.mock import MockFlight
from skydeck.sim.simvars import apply_profile, find_profile, load_profiles, load_simvars


@pytest.fixture(scope="module")
def simvars():
    return load_simvars()


def test_mock_provides_exactly_the_configured_simvars(simvars):
    assert MockFlight().raw().keys() == simvars.keys()


def test_every_simvar_is_used(simvars):
    used = set(re.findall(r'"(\w+)"', inspect.getsource(telemetry.build_telemetry)))
    assert simvars.keys() <= used


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Airbus A320 Neo FlyByWire A32NX", "fbw_a32nx"),
        ("FenixA320 CFM", "fenix_a320"),
        ("Cessna Skyhawk G1000 Asobo", "cessna_172"),
        ("Cessna 152 Asobo", "cessna_152"),
        ("A-4E Skyhawk", None),
        ("Airbus A320 Neo Asobo", None),
    ],
)
def test_profile_matching(simvars, title, expected):
    profile = find_profile(title, load_profiles(simvars))
    assert (profile.id if profile else None) == expected


def test_overrides_replace_only_their_own_variables(simvars):
    profile = find_profile("A32NX", load_profiles(simvars))
    applied = {v.key: v for v in apply_profile(simvars, profile)}
    assert applied["ap_master"].var == "L:A32NX_AUTOPILOT_ACTIVE"
    assert applied["ias"] == simvars["ias"]


def test_bad_config_is_reported(tmp_path, simvars):
    (tmp_path / "x.toml").write_text('name="X"\nmatch="x"\n[overrides]\nnope={var="L:A"}')
    with pytest.raises(ValueError, match="nope"):
        load_profiles(simvars, tmp_path)
    (tmp_path / "x.toml").write_text('name="X"\nmatch="x"\n[v_speeds]\nvr=900')
    with pytest.raises(ValueError, match="250"):
        load_profiles(simvars, tmp_path)
    (tmp_path / "vars.toml").write_text('[ias]\nvar="A"')
    with pytest.raises(ValueError, match="unit"):
        load_simvars(tmp_path / "vars.toml")
