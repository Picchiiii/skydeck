"""Certificates, the second port and what changes over HTTPS."""

import asyncio
import json
import re
import socket
import ssl
import threading
import time
import urllib.request
from datetime import UTC, datetime, timedelta

import pytest
import uvicorn
import websockets
from cryptography import x509
from fastapi.testclient import TestClient

from skydeck import certificates
from skydeck.__main__ import parse_args
from skydeck.app import WEB_DIR, create_app
from skydeck.server import DualServer
from skydeck.sim.mock import MockSource

ADDRESS = "192.168.1.20"


def read(path):
    return x509.load_pem_x509_certificate(path.read_bytes())


def names(folder):
    server = read(folder / "server.crt")
    found = server.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return {str(n.value) for n in found}


def test_certificates_are_kept_until_they_no_longer_fit(tmp_path):
    authority = certificates.prepare(tmp_path, [ADDRESS])
    first = authority.read_bytes(), (tmp_path / "server.crt").read_bytes()
    assert {"127.0.0.1", ADDRESS, "localhost"} <= names(tmp_path)
    certificates.prepare(tmp_path, [ADDRESS])
    assert first == (authority.read_bytes(), (tmp_path / "server.crt").read_bytes())
    # A new address needs a new server certificate, but nothing new on the phones.
    certificates.prepare(tmp_path, ["10.0.0.7"])
    assert "10.0.0.7" in names(tmp_path) and authority.read_bytes() == first[0]


def test_only_private_addresses_are_certified(tmp_path):
    authority = certificates.prepare(tmp_path, ["8.8.8.8", "169.254.1.1", "fd00::1", ADDRESS])
    assert not {"8.8.8.8", "169.254.1.1", "fd00::1"} & names(tmp_path)
    limits = read(authority).extensions.get_extension_for_class(x509.NameConstraints)
    assert limits.critical and len(limits.value.permitted_subtrees) >= 6


def test_renewed_before_it_expires_or_when_damaged(tmp_path, monkeypatch):
    monkeypatch.setattr(certificates, "SERVER_DAYS", 20)
    certificates.prepare(tmp_path, [])
    monkeypatch.setattr(certificates, "SERVER_DAYS", 365)
    authority = certificates.prepare(tmp_path, []).read_bytes()
    left = read(tmp_path / "server.crt").not_valid_after_utc - datetime.now(UTC)
    assert left > timedelta(days=300)
    (tmp_path / "server.key").write_text("nonsense")
    assert certificates.prepare(tmp_path, []).read_bytes() == authority
    certificates.server_context(tmp_path)
    (tmp_path / "authority.key").write_text("nonsense")
    assert certificates.prepare(tmp_path, []).read_bytes() != authority
    certificates.server_context(tmp_path)


def test_a_renamed_pc_gets_a_new_authority(tmp_path, monkeypatch):
    old = certificates.prepare(tmp_path, []).read_bytes()
    monkeypatch.setattr(socket, "gethostname", lambda: "Other-PC")
    assert certificates.prepare(tmp_path, []).read_bytes() != old
    assert "other-pc" in names(tmp_path)


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def server(tmp_path):
    """Run the real server on two ports."""
    authority = certificates.prepare(tmp_path, [])
    port, secure = free_port(), free_port()
    starts = []

    def source(on_sample, on_status):
        starts.append(1)
        return MockSource(on_sample, on_status)

    app = create_app(source, mock=True, port=port, https_port=secure, certificate=authority)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None)
    running = DualServer(config, secure, certificates.server_context(tmp_path))
    thread = threading.Thread(target=running.run)
    thread.start()
    until = time.monotonic() + 20
    while len(getattr(running, "servers", ())) < 2 and time.monotonic() < until:
        time.sleep(0.05)
    yield port, secure, authority, starts
    running.should_exit = True
    thread.join(20)
    assert not thread.is_alive()


def test_both_ports_serve_one_application(server):
    port, secure, authority, starts = server
    trusting = ssl.create_default_context(cafile=str(authority))
    trusting.verify_flags |= ssl.VERIFY_X509_STRICT
    for name in ("localhost", "127.0.0.1"):
        with urllib.request.urlopen(f"https://{name}:{secure}/api/version", context=trusting) as r:
            assert json.load(r)["name"] == "SkyDeck"
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/certificate") as answer:
        assert answer.headers["content-type"] == "application/x-x509-ca-cert"
        assert answer.read() == authority.read_bytes()
    with pytest.raises(OSError, match="certificate verify failed"):
        urllib.request.urlopen(f"https://localhost:{secure}/api/version")

    async def first_message(origin):
        async with websockets.connect(
            f"wss://localhost:{secure}/ws", ssl=trusting, origin=origin
        ) as live:
            return json.loads(await live.recv())["type"]

    assert asyncio.run(first_message(f"https://localhost:{secure}")) == "hello"
    # The plain page is another origin and stays outside.
    with pytest.raises(websockets.InvalidStatus):
        asyncio.run(first_message(f"http://localhost:{port}"))
    assert starts == [1]


def test_https_session_is_separate_and_secure(tmp_path):
    app = create_app(lambda s, st: MockSource(s, st), mock=True, https_port=8443)
    with TestClient(app, base_url="https://127.0.0.1:8443", client=("127.0.0.1", 1)) as client:
        client.put("/api/controls/pin", json={"pin": "2468"})
        answer = client.post("/api/controls/unlock", json={"pin": "2468"})
        cookie = answer.headers["set-cookie"]
        assert cookie.startswith("skydeck_session_https=") and "Secure" in cookie
        assert client.get("/api/controls").json()["unlocked"]
        assert not client.get("http://127.0.0.1:8420/api/controls").json()["unlocked"]
        client.post("http://127.0.0.1:8420/api/controls/unlock", json={"pin": "2468"})
        assert client.get("http://127.0.0.1:8420/api/controls").json()["unlocked"]


def test_connect_lists_https_only_when_it_is_on(monkeypatch):
    monkeypatch.setattr("skydeck.api.routes.lan_addresses", lambda: [ADDRESS])
    for port, expected in ((None, []), (8443, [f"https://{ADDRESS}:8443"])):
        app = create_app(lambda s, st: MockSource(s, st), mock=True, https_port=port)
        with TestClient(app, base_url="http://127.0.0.1:8420", client=("127.0.0.1", 1)) as client:
            assert client.get("/api/connect").json()["secure_urls"] == expected
            if not port:
                assert client.get("/api/certificate").status_code == 404


def test_connect_uses_the_address_chosen_by_the_user():
    app = create_app(lambda s, st: MockSource(s, st), mock=True, https_port=8443, lan_ip=ADDRESS)
    with TestClient(app, base_url="http://127.0.0.1:8420", client=("127.0.0.1", 1)) as client:
        answer = client.get("/api/connect").json()
    assert answer["urls"] == [f"http://{ADDRESS}:8420"]
    assert answer["secure_urls"] == [f"https://{ADDRESS}:8443"]


def test_private_keys_are_not_served(server):
    port = server[0]
    for path in ("authority.key", "https/authority.key", "api/certificate/../authority.key"):
        with pytest.raises(urllib.error.HTTPError, match="404"):
            urllib.request.urlopen(f"http://127.0.0.1:{port}/{path}")


def test_ports_must_differ():
    with pytest.raises(SystemExit):
        parse_args(["--https", "--port", "8443"])
    assert not parse_args([]).https


def test_service_worker_keeps_the_whole_page_and_no_data():
    listed = re.findall(r'^  "(/.*)",$', (WEB_DIR / "sw.js").read_text(encoding="utf-8"), re.M)
    skipped = {"/index.html", "/sw.js", "/fonts/LICENSE-MonaSans.txt", "/vendor/leaflet/LICENSE"}
    present = {f"/{p.relative_to(WEB_DIR).as_posix()}" for p in WEB_DIR.rglob("*") if p.is_file()}
    assert set(listed) == (present - skipped) | {"/"}
    assert not any(path.startswith(("/api", "/ws")) for path in listed)
