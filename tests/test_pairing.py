"""The code on the PC's screen connects exactly one other device."""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from skydeck.app import create_app
from skydeck.pairing import LENGTH, LETTERS, OPEN_PATHS, Pairing, device_name
from skydeck.settings import Settings
from skydeck.sim.mock import MockSource

HOST = "192.168.1.20:8420"
PAIRED = "skydeck_device"


@pytest.fixture
def app():
    return create_app(lambda s, st: MockSource(s, st, start="cruise"), mock=True)


def device(app, address="192.168.1.50", host=HOST, agent="Android"):
    return TestClient(
        app, base_url=f"http://{host}", client=(address, 5000), headers={"user-agent": agent}
    )


def test_codes_are_new_every_time():
    codes = {Pairing().key for _ in range(200)}
    assert len(codes) == 200
    assert all(len(c) == LENGTH and set(c) <= set(LETTERS) for c in codes)


def test_a_code_works_once_and_for_one_device():
    pairing = Pairing()
    first_key = pairing.key
    assert pairing.claim("WRONG", "x") is None and pairing.snapshot() is None
    first = pairing.claim(pairing.shown_key.lower(), "iPhone")
    assert pairing.allows(first) and pairing.snapshot()["name"] == "iPhone"
    assert pairing.claim(first_key, "x") is None and pairing.allows(first)
    second = pairing.claim(pairing.key, "iPad")
    assert pairing.allows(second) and not pairing.allows(first)
    pairing.disconnect()
    assert not pairing.allows(second) and pairing.snapshot() is None
    assert not pairing.allows("") and not pairing.allows(None) and not pairing.allows("é")


def test_every_endpoint_waits_for_the_code(app):
    phone = device(app)
    closed = 0
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if path in OPEN_PATHS:
                continue
            answer = phone.request(method, path.replace("{", "").replace("}", ""), json={})
            assert answer.status_code == 401 and "Scan the code" in answer.json()["detail"], path
            closed += 1
    assert closed > 40
    for path in ("/api/docs", "/api/openapi.json", "/api//settings", "/api/settings/"):
        assert phone.get(path).status_code == 401, path
    with pytest.raises(WebSocketDisconnect), phone.websocket_connect(f"ws://{HOST}/ws"):
        pass
    phone.cookies.set(PAIRED, "guess")
    assert phone.get("/api/settings").status_code == 401
    # The page to enter the code has to load, and the app has to find the PC.
    assert phone.get("/pair.html").status_code == 200
    state = phone.get("/api/pair").json()
    assert state["connected"] is False and state["away_url"] is None
    assert not any(app.state.pairing.key in str(value) for value in state.values())


def test_a_second_device_replaces_the_first(app):
    pc, first, second = device(app, "127.0.0.1", "localhost:8420"), device(app), device(app)
    with pc:
        assert first.post("/api/pair", json={"key": "AAAA-AAAA"}).status_code == 403
        assert first.post("/api/pair", json={"key": app.state.pairing.key}).status_code == 200
        assert first.get("/api/settings").status_code == 200
        with first.websocket_connect(f"ws://{HOST}/ws") as socket:
            assert socket.receive_json()["data"]["pc"] is False
            assert second.post("/api/pair", json={"key": app.state.pairing.key}).status_code == 200
            with pytest.raises(WebSocketDisconnect):  # Cut off at once, not at the next visit.
                for _ in range(50):
                    socket.receive_json()
        assert first.get("/api/settings").status_code == 401
        assert second.get("/api/settings").status_code == 200
        assert second.get("/api/pair").json()["connected"] is True
        assert pc.get("/api/connect").json()["device"]["name"] == "Android device"
        assert pc.delete("/api/pair").status_code == 200
        assert second.get("/api/settings").status_code == 401
        assert second.delete("/api/pair").status_code == 401
        assert pc.get("/api/settings").status_code == 200


def test_the_code_is_shown_on_the_pc_only(app, monkeypatch):
    monkeypatch.setattr("skydeck.api.routes.lan_addresses", lambda: ["192.168.1.20"])
    pc, phone = device(app, "127.0.0.1", "localhost:8420"), device(app)
    code = pc.get("/api/connect").json()["code"]
    assert code["text"] == app.state.pairing.shown_key and "<svg" in code["qr_svg"]
    phone.post("/api/pair", json={"key": code["text"]})
    assert phone.get("/api/connect").json()["code"] is None
    assert pc.get("/api/connect").json()["code"]["text"] != code["text"]


def test_closing_skydeck_ends_the_connection(app):
    phone = device(app)
    phone.post("/api/pair", json={"key": app.state.pairing.key})
    again = device(create_app(lambda s, st: MockSource(s, st), mock=True))
    again.cookies = phone.cookies
    assert again.get("/api/settings").status_code == 401


def test_a_code_can_be_used_from_away(app):
    app.state.hub.tracker.change_settings(Settings(away=True))
    app.state.away.address = "100.101.102.103"
    phone = TestClient(app, base_url="http://100.101.102.103:8420", client=("100.90.80.70", 1))
    assert phone.get("/api/settings").status_code == 401
    assert phone.post("/api/pair", json={"key": app.state.pairing.key}).status_code == 200
    assert phone.get("/api/settings").status_code == 200
    assert phone.get("/api/pair").json()["away_url"] == "http://100.101.102.103:8420"
    assert phone.patch("/api/settings", json={"g_limit": 5}).status_code == 403


@pytest.mark.parametrize(
    ("agent", "name"),
    [
        ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)", "iPhone"),
        ("Mozilla/5.0 (Linux; Android 16; SM-S921B)", "Android device"),
        ("Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Windows PC"),
        ("", "Another device"),
    ],
)
def test_device_names(agent, name):
    assert device_name(agent) == name
