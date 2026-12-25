"""The page about SkyDeck: the download appears only when it is on."""

import importlib.util
import re
from pathlib import Path

import pytest

WEBSITE = Path(__file__).resolve().parent.parent / "website"
spec = importlib.util.spec_from_file_location("publish", WEBSITE / "publish.py")
publish = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publish)

VALUES = {"version": "9.8.7", "maker": "Someone", "url": "https://example.org", "size": "21"}
PAGE = (WEBSITE / "index.html").read_text(encoding="utf-8")


def test_download_is_shown_only_when_on():
    on, off = (publish.fill(PAGE, state, VALUES) for state in (True, False))
    assert on.count('href="/SkyDeck.exe"') == 2 and "9.8.7" in on
    assert "not open yet" not in on and "not open yet" in off
    assert 'href="/SkyDeck.apk"' in on and "app-code.svg" in on
    assert "SkyDeck.exe" not in off and "SkyDeck.apk" not in off


def test_a_missing_value_is_an_error():
    with pytest.raises(ValueError, match="maker"):
        publish.fill(PAGE, False, {"version": "1", "url": "x", "size": ""})


def test_all_files_exist():
    files = set(re.findall(r'(?:src|href)="/([^"]+\.\w+)"', PAGE))
    files -= {"SkyDeck.exe", "SkyDeck.apk", "img/app-code.svg"}  # Added by publish.py.
    assert files and all((WEBSITE / name).is_file() for name in files)
    assert (WEBSITE / "img/share.png").is_file()
