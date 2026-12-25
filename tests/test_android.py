"""The Android app and the pages must agree on names, because no compiler checks that."""

import re
from pathlib import Path

from skydeck.app import WEB_DIR, create_app
from skydeck.sim.mock import MockSource

JAVA = Path(__file__).parent.parent / "android/app/src/main/java/io/github/picchiiii/skydeck"


def java(name):
    return (JAVA / f"{name}.java").read_text(encoding="utf-8")


def test_the_page_calls_only_methods_of_the_bridge():
    offered = set(re.findall(r"@JavascriptInterface\s+public \w+ (\w+)\(", java("Bridge")))
    scripts = "".join(p.read_text(encoding="utf-8") for p in (WEB_DIR / "js").glob("*.js"))
    assert set(re.findall(r"\bnative\.(\w+)\(", scripts)) == offered
    assert "window.SkyDeckApp" in scripts and '"SkyDeckApp"' in java("MainActivity")
    assert "window.skydeckBack =" in scripts and "window.skydeckBack" in java("MainActivity")


def test_stored_answers_exist():
    app = create_app(lambda s, st: MockSource(s, st), mock=True)
    paths = [p for p, methods in app.openapi()["paths"].items() if "get" in methods]
    sync = java("Sync")
    always = re.search(r"ALWAYS = \{(.*?)\}", sync)[1]
    assert {f"/api/{name}" for name in re.findall(r'"(\w+)"', always)} <= set(paths)
    kept = re.compile(re.search(r'KEPT = Pattern.compile\("(.*?)"\)', sync)[1])
    stored = {re.sub(r"\{\w+\}", "{id}", p) for p in paths if kept.fullmatch(p)}
    assert {"/api/logbook", "/api/flights/{id}", "/api/flights/{id}/recording"} <= stored
    assert not any("backup" in p or "control" in p for p in stored)


def test_the_list_of_pages_can_be_read():
    sync = java("Sync")
    pattern = re.search(r'FILE = Pattern.compile\("(.*?)", Pattern', sync)[1]
    pattern = pattern.replace('\\"', '"').replace("\\\\", "\\")
    worker = (WEB_DIR / "sw.js").read_text(encoding="utf-8")
    files = re.findall(pattern, worker, re.MULTILINE)
    assert "/" in files and "/js/native.js" in files
    assert {f"/js/{p.name}" for p in (WEB_DIR / "js").glob("*.js")} <= set(files)
