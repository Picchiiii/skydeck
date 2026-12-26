"""Signing SkyDeck.exe: only when a certificate is set up, and checked afterwards."""

import importlib.util
from pathlib import Path

import pytest

PACKAGING = Path(__file__).resolve().parent.parent / "packaging"
spec = importlib.util.spec_from_file_location("sign", PACKAGING / "sign.py")
sign = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sign)


def test_without_a_certificate_nothing_happens(tmp_path, monkeypatch):
    monkeypatch.setattr(sign.subprocess, "run", lambda *a, **k: pytest.fail("ran"))
    assert sign.sign(tmp_path / "SkyDeck.exe", {}) is False
    assert sign.choice({"SKYDECK_SIGN_THUMBPRINT": "  "}) is None


def test_a_thumbprint_or_options_choose_the_certificate():
    assert sign.choice({"SKYDECK_SIGN_THUMBPRINT": "ab cd 12"}) == ["/sha1", "abcd12"]
    options = r'/dlib "C:\Trusted Signing\Azure.CodeSigning.Dlib.dll" /dmdf C:\keys\meta.json'
    assert sign.choice({"SKYDECK_SIGN_ARGS": options}) == [
        "/dlib",
        r"C:\Trusted Signing\Azure.CodeSigning.Dlib.dll",
        "/dmdf",
        r"C:\keys\meta.json",
    ]


def test_it_signs_with_a_timestamp_and_verifies(tmp_path, monkeypatch):
    exe = tmp_path / "SkyDeck.exe"
    exe.write_bytes(b"MZ")
    ran = []

    class Done:
        returncode = 0

    monkeypatch.setattr(sign.subprocess, "run", lambda command, check: ran.append(command) or Done)
    environment = {"SKYDECK_SIGN_THUMBPRINT": "ABC", "SKYDECK_SIGNTOOL": "signtool.exe"}
    assert sign.sign(exe, environment) is True
    assert ran == [
        [
            "signtool.exe",
            "sign",
            "/sha1",
            "ABC",
            "/fd",
            "SHA256",
            "/tr",
            sign.TIMESTAMP_URL,
            "/td",
            "SHA256",
            str(exe),
        ],
        ["signtool.exe", "verify", "/pa", str(exe)],
    ]


def test_a_failed_signature_stops_the_release(tmp_path, monkeypatch):
    exe = tmp_path / "SkyDeck.exe"
    exe.write_bytes(b"MZ")

    class Failed:
        returncode = 1

    monkeypatch.setattr(sign.subprocess, "run", lambda command, check: Failed)
    with pytest.raises(sign.SigningError, match="sign failed"):
        sign.sign(exe, {"SKYDECK_SIGN_THUMBPRINT": "ABC", "SKYDECK_SIGNTOOL": "signtool.exe"})
    with pytest.raises(sign.SigningError, match="does not exist"):
        sign.sign(tmp_path / "missing.exe", {"SKYDECK_SIGN_THUMBPRINT": "ABC"})
