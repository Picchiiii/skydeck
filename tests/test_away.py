"""Watching from away: who gets in, and that nobody can change anything."""

import subprocess

import pytest
from conftest import connect_device
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from skydeck import away
from skydeck.app import create_app
from skydeck.network import is_local_address
from skydeck.settings import Settings
from skydeck.sim.mock import MockSource

PC = "100.101.102.103"
PHONE = "100.90.80.70"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(away, "find_address", lambda: (True, PC))
    return create_app(lambda s, st: MockSource(s, st, start="cruise"), mock=True)


def client(app, address=PHONE, server=PC):
    return connect_device(TestClient(app, base_url=f"http://{server}:8420", client=(address, 5000)))


def turn_on(app):
    app.state.hub.tracker.change_settings(Settings(away=True))
    app.state.away.address = PC


def test_addresses():
    assert all(map(away.is_away_address, [PC, "::ffff:100.64.0.1", "fd7a:115c:a1e0::5"]))
    assert not any(map(away.is_away_address, ["100.128.0.1", "192.168.1.5", "fd00::1", "", "x"]))
    # They must never count as the home network, which may use the controls.
    assert not is_local_address(PHONE) and not is_local_address("fd7a:115c:a1e0::5")


def test_closed_until_turned_on(app):
    assert client(app).get("/api/version").status_code == 403
    with pytest.raises(WebSocketDisconnect), client(app).websocket_connect("/ws"):
        pass


def test_watching(app):
    turn_on(app)
    with client(app) as phone:
        turn_on(app)
        assert phone.get("/").status_code == 200
        assert phone.get("/api/logbook").status_code == 200
        with phone.websocket_connect(f"ws://{PC}:8420/ws") as socket:
            assert socket.receive_json()["data"]["away"] is True
            app.state.hub.tracker.change_settings(Settings(away=False))
            with pytest.raises(WebSocketDisconnect):  # Turning it off ends it at once.
                for _ in range(50):
                    socket.receive_json()


def test_nothing_can_be_changed_from_away(app):
    turn_on(app)
    phone = client(app)
    paths = app.openapi()["paths"]
    changes = [(m.upper(), p) for p, methods in paths.items() for m in methods if m != "get"]
    assert len(changes) > 15 and ("POST", "/api/controls") in changes
    changes.remove(("POST", "/api/pair"))  # Entering the code, see test_pairing.py.
    for method, path in changes:
        answer = phone.request(method, path.replace("{", "").replace("}", ""), json={})
        assert answer.status_code == 403 and "only watch" in answer.json()["detail"], path
    for path in ("/api/backup", "/api/backups", "/api/docs"):
        assert phone.get(path).status_code == 403


@pytest.mark.parametrize(
    ("address", "server", "headers"),
    [
        (PHONE, "192.168.1.20", {}),  # A provider's network that uses the same addresses.
        (PHONE, PC, {"host": "evil.example"}),
        (PHONE, PC, {"host": "192.168.1.20:8420"}),
        (PHONE, PC, {"origin": "http://evil.example"}),
        ("8.8.8.8", PC, {}),
        ("fd7a:115c:a1e0::5", PC, {"host": "evil.example"}),
    ],
)
def test_others_stay_out(app, address, server, headers):
    turn_on(app)
    assert client(app, address, server).get("/api/version", headers=headers).status_code == 403


def test_only_the_pc_turns_it_on(app):
    home = TestClient(app, base_url="http://192.168.1.20:8420", client=("192.168.1.5", 1))
    connect_device(home)
    with TestClient(app, base_url="http://localhost:8420", client=("127.0.0.1", 1)) as pc:
        assert home.patch("/api/settings", json={"away": True}).status_code == 403
        assert home.patch("/api/settings", json={"away": False}).status_code == 200  # as it is
        assert home.get("/api/connect").json()["on_pc"] is False
        assert pc.get("/api/connect").json()["away"]["url"] is None
        assert pc.patch("/api/settings", json={"away": True}).json()["away"] is True
        state = pc.get("/api/connect").json()
        assert state["away"] == {"on": True, "installed": True, "url": f"http://{PC}:8420"}
        found = pc.get("/api/pair").json()
        assert len(found["id"]) == 32 and found["away_url"] == f"http://{PC}:8420"
        # A backup made while it was on does not turn it on again.
        backup = pc.get("/api/backup").content
        pc.patch("/api/settings", json={"away": False})
        app.state.hub.tracker._trip = None  # Restoring waits for the end of a flight.
        app.state.hub.on_sample = lambda _: None
        assert pc.put("/api/backup", content=backup).status_code == 200
        assert pc.get("/api/settings").json()["away"] is False
    assert client(app).get("/api/version").status_code == 403


@pytest.mark.parametrize(
    ("output", "code", "address"),
    [(f"{PC}\n", 0, PC), ("", 1, None), ("NoState\n", 0, None), ("192.168.1.2\n", 0, None)],
)
def test_asking_tailscale(monkeypatch, output, code, address):
    monkeypatch.setattr(away, "_program", lambda: "tailscale")
    result = subprocess.CompletedProcess([], code, output, "")
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: result)
    assert away.find_address() == (True, address)


def test_without_tailscale(monkeypatch):
    monkeypatch.setattr(away, "_program", lambda: None)
    assert away.find_address() == (False, None)
