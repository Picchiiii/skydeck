"""Start-up behaviour of the .exe. packaging/smoke_test.py checks the built file itself."""

import sys

import pytest

from skydeck import __main__, doctor, standalone


@pytest.fixture
def window(monkeypatch):
    """Pretend to run in a window that closes with SkyDeck; return the prompts."""
    prompts = []
    monkeypatch.setattr(standalone, "owns_console", lambda: True)
    monkeypatch.setattr(standalone.ctypes, "WinDLL", lambda _: Kernel(), raising=False)
    monkeypatch.setattr("builtins.input", prompts.append)
    monkeypatch.setattr(sys, "argv", ["SkyDeck.exe"])
    return prompts


class Kernel:
    """Stands in for kernel32."""

    def SetConsoleTitleW(self, title):
        assert title == "SkyDeck"


def fail():
    raise RuntimeError("broken")


@pytest.mark.parametrize(
    ("main", "code", "waits"),
    [
        (lambda: 0, 0, 0),
        (lambda: 1, 1, 1),
        (fail, 1, 1),
        (lambda: __main__.main(["--nonsense"]), 2, 1),
        (lambda: __main__.main(["--version"]), 0, 0),
    ],
)
def test_errors_stay_readable(window, main, code, waits):
    assert standalone.run(main) == code
    assert len(window) == waits


def test_check_result_stays_readable(window, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["SkyDeck.exe", "--check"])
    assert standalone.run(lambda: 0) == 0 and len(window) == 1


def test_terminal_users_are_not_kept_waiting(window, monkeypatch):
    monkeypatch.setattr(standalone, "owns_console", lambda: False)
    assert standalone.run(lambda: 1) == 1 and not window


def test_page_opens_by_itself_only_from_the_exe():
    assert __main__.parse_args([]).open is standalone.FROZEN is False
    assert __main__.parse_args(["--open"]).open
    assert not __main__.parse_args(["--open", "--no-open"]).open


def test_licenses(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(standalone, "LICENSES", tmp_path)
    assert __main__.main(["--licenses"]) == 0
    assert "site-packages" in capsys.readouterr().out
    (tmp_path / "Thing 1.0.txt").write_text("Permission is granted")
    __main__.main(["--licenses"])
    assert "Thing 1.0" in (text := capsys.readouterr().out) and "Permission" in text


def test_check_explains_the_firewall(monkeypatch, capsys):
    monkeypatch.setattr(doctor.sys, "platform", "win32")
    monkeypatch.setattr("skydeck.sim.bridge.load_dll", lambda: None)
    monkeypatch.setattr(doctor, "read_facts", lambda: {"networks": [], "running": True})
    monkeypatch.setattr(doctor, "lan_addresses", lambda: ["192.168.1.20"])
    monkeypatch.setattr(doctor, "check_firewall", lambda *_: [("Wi-Fi", "Public", "missing")])
    assert doctor.run_checks([8420, 8443]) == 1
    text = capsys.readouterr().out
    assert "-LocalPort 8420,8443 -Profile Private" in text and "Private in" in text
    monkeypatch.setattr(doctor, "check_firewall", lambda *_: [("Wi-Fi", "Private", "allowed")])
    assert doctor.run_checks([8420]) == 0
    assert "New-NetFirewallRule" not in capsys.readouterr().out
