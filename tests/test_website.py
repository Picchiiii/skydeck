"""The page about SkyDeck: the download appears only when it is on."""

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

from skydeck.update import parse_release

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


CHANGELOG = """# Changelog

## [9.8.7] - 2026-12-26

### Added

- **Automatic updates.** See [the guide](docs/USER_GUIDE.md), with `code`
  that goes on in the next line.

## [9.8.6] - 2026-12-25

- Older.
"""


def test_release_notes_are_plain_text():
    notes = publish.release_notes(CHANGELOG, "9.8.7")
    assert notes == (
        "Added:\n- Automatic updates. See the guide, with code that goes on in the next line."
    )
    assert publish.release_notes(CHANGELOG, "1.0.0") == ""


def test_the_update_file_describes_both_downloads(tmp_path, monkeypatch):
    exe, apk = tmp_path / "SkyDeck.exe", tmp_path / "app-release.apk"
    exe.write_bytes(b"windows")
    apk.write_bytes(b"android")
    (tmp_path / "output-metadata.json").write_text(
        '{"elements": [{"versionName": "9.8.7", "versionCode": 90807}]}'
    )
    monkeypatch.setattr(publish, "EXE", exe)
    monkeypatch.setattr(publish, "APK", apk)
    info = publish.update_info("9.8.7", "https://example.org", "Notes")
    assert info["version"] == "9.8.7" and info["notes"] == "Notes"
    assert info["windows"] == {
        "url": "https://example.org/SkyDeck.exe",
        "size": 7,
        "sha256": hashlib.sha256(b"windows").hexdigest(),
    }
    assert info["android"]["versionCode"] == 90807
    assert info["android"]["sha256"] == hashlib.sha256(b"android").hexdigest()
    # The app on the PC must accept what the website publishes.
    assert parse_release(info, "https://example.org/update.json").size == 7


def test_the_update_file_is_never_cached():
    config = json.loads((WEBSITE / "vercel.json").read_text(encoding="utf-8"))
    [rule] = [r for r in config["headers"] if r["source"] == "/update.json"]
    assert {"key": "Cache-Control", "value": "no-cache"} in rule["headers"]
