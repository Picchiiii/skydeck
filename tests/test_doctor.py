"""Firewall rule evaluation."""

import pytest

from skydeck.doctor import firewall_verdict

PY = r"C:\Python312\python.exe"
ALLOW = rf"v2.31|Action=Allow|Active=TRUE|Dir=In|Protocol=6|Profile=Public|App={PY.lower()}|Name=x|"

PORT_RULE = "v2.31|Action=Allow|Active=TRUE|Dir=In|Protocol=6|LPort=8420|Name=SkyDeck|"


@pytest.mark.parametrize(
    ("rules", "category", "expected"),
    [
        ([], "Public", "missing"),
        ([ALLOW], "Public", "allowed"),
        ([ALLOW], "Private", "missing"),
        ([ALLOW, ALLOW.replace("Allow", "Block")], "Public", "blocked"),
        ([ALLOW.replace("TRUE", "FALSE")], "Public", "missing"),
        ([ALLOW.replace("Dir=In", "Dir=Out")], "Public", "missing"),
        ([ALLOW.replace("Protocol=6", "Protocol=17")], "Public", "missing"),
        ([ALLOW.replace("python.exe", "other.exe")], "Public", "missing"),
        ([PORT_RULE], "Private", "allowed"),
        ([PORT_RULE.replace("8420", "80")], "Private", "missing"),
    ],
)
def test_firewall_verdict(rules, category, expected):
    assert firewall_verdict(rules, PY, 8420, category) == expected
