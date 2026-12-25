"""HTTP, WebSocket and LAN-only behaviour of the whole application."""

import asyncio

import pytest
from conftest import connect_device
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from skydeck import __version__
from skydeck.app import create_app
from skydeck.hub import Client, Hub
from skydeck.network import is_local_address
from skydeck.sim.mock import MockSource
from skydeck.sim.source import SimStatus

HOST = "192.168.1.20:8420"


def make_client(address="192.168.1.50", **mock_options):
    app = create_app(lambda s, st: MockSource(s, st, **mock_options), mock=True)
    return connect_device(TestClient(app, base_url=f"http://{HOST}", client=(address, 5000)))


@pytest.fixture
def client():
    with make_client(start="cruise") as c:
        yield c


def read_until(socket, kind):
    for _ in range(20):
        message = socket.receive_json()
        if message["type"] == kind:
            return message["data"]
    raise AssertionError(f"no {kind} message")


def test_version_and_page(client):
    assert client.get("/api/version").json() == {"name": "SkyDeck", "version": __version__}
    page = client.get("/")
    assert "SkyDeck" in page.text
    assert page.headers["cache-control"] == "no-cache"


def test_websocket_streams_live_data(client):
    with client.websocket_connect(f"ws://{HOST}/ws") as socket:
        assert socket.receive_json() == {
            "type": "hello",
            "data": {
                "version": __version__,
                "mock": True,
                "away": False,
                "pc": False,
                "session": None,
                "device": None,
            },
        }
        assert read_until(socket, "status")["status"] in ("waiting", "live")
        first = read_until(socket, "telemetry")
        assert first["alt_msl_ft"] > 17_000
        assert read_until(socket, "telemetry")["time_utc_s"] >= first["time_utc_s"]
    assert client.get("/api/telemetry").json()["aircraft"]
    assert client.get("/api/status").json()["status"] == "live"


def test_closing_a_websocket_is_always_clean(client):
    # The fault this guards against showed up in about 1 of 25 closes.
    for count in range(200):
        with client.websocket_connect(f"ws://{HOST}/ws") as socket:
            for _ in range(count % 4):
                socket.receive_json()
    assert client.app.state.hub.client_count == 0


def test_telemetry_is_503_without_data():
    app = create_app(lambda s, st: MockSource(s, st), mock=True)
    # Not entering the context manager keeps the source from starting.
    client = TestClient(app, base_url=f"http://{HOST}", client=("127.0.0.1", 1))
    assert client.get("/api/telemetry").status_code == 503


@pytest.mark.parametrize(
    ("address", "headers", "status"),
    [
        ("192.168.1.50", {}, 200),
        ("127.0.0.1", {"host": "localhost:8420"}, 200),
        ("8.8.8.8", {}, 403),
        ("192.168.1.50", {"host": "evil.example"}, 403),
        ("192.168.1.50", {"origin": "http://evil.example"}, 403),
        ("192.168.1.50", {"origin": f"http://{HOST}"}, 200),
        ("192.168.1.50", {"host": "[broken"}, 403),
    ],
)
def test_only_local_requests_are_served(address, headers, status):
    assert make_client(address).get("/api/version", headers=headers).status_code == status


def test_foreign_website_cannot_open_the_websocket():
    with (
        pytest.raises(WebSocketDisconnect),
        make_client().websocket_connect(
            f"ws://{HOST}/ws", headers={"origin": "http://evil.example"}
        ),
    ):
        pass


def test_local_addresses():
    assert all(map(is_local_address, ["10.0.0.2", "172.16.1.1", "127.0.0.1", "::ffff:192.168.0.9"]))
    assert not any(map(is_local_address, ["1.1.1.1", "0.0.0.0", "example.com", "", "172.32.0.1"]))


def test_slow_client_gets_newest_telemetry_but_every_event():
    async def scenario():
        client = Client()
        for n in range(3):
            client.push({"type": "telemetry", "n": n})
            client.push({"type": "event", "n": n})
        return [await client.next() for _ in range(4)]

    messages = asyncio.run(scenario())
    assert [m["n"] for m in messages] == [0, 1, 2, 2]
    assert messages[-1]["type"] == "telemetry"


def test_losing_the_sim_clears_old_data():
    hub = Hub()
    hub.on_sample({"ias": 100.0})
    hub.on_status(SimStatus.WAITING)
    assert hub.telemetry is None
