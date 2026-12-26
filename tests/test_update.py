"""Updates of SkyDeck.exe: versions, the update file, checksums and the restart."""

import asyncio
import hashlib

import pytest
from conftest import connect_device
from fastapi.testclient import TestClient

from skydeck import __version__, online, update
from skydeck.app import create_app
from skydeck.sim.mock import MockSource
from skydeck.update import UpdateError, Updater, is_newer, parse_release, parse_version

SITE = "https://skydeck-copilot.vercel.app/update.json"
EXE = b"MZ pretend this is SkyDeck 9.0.0"


def published(version="9.0.0", body=EXE, **windows):
    return {
        "version": version,
        "notes": "New things.",
        "windows": {
            "url": "https://skydeck-copilot.vercel.app/SkyDeck.exe",
            "size": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            **windows,
        },
        "android": {"versionCode": 90000},
    }


def fake_fetch(answer, status=200):
    async def fetch(url, params, service):
        return status, answer

    return fetch


def fake_download(body):
    def download(url, target, max_bytes, progress=None):
        target.write_bytes(body)
        if progress:
            progress(len(body))
        return hashlib.sha256(body).hexdigest()

    return download


def updater(tmp_path, answer=None, body=EXE, **options):
    return Updater(
        SITE,
        "1.7.0",
        [tmp_path / "updates"],
        lambda: True,
        fetch=fake_fetch(published() if answer is None else answer),
        download=fake_download(body),
        **options,
    )


# --- Versions -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("published_version", "installed", "newer"),
    [
        ("1.7.0", "1.6.0", True),
        ("1.10.0", "1.9.3", True),  # Numbers, not text.
        ("2.0.0", "1.99.99", True),
        ("1.6.1", "1.6.0", True),
        ("1.6.0", "1.6.0", False),
        ("1.5.9", "1.6.0", False),
        ("1.7", "1.6.0", False),
        ("1.7.0-beta", "1.6.0", False),
        ("", "1.6.0", False),
        (None, "1.6.0", False),
        (170, "1.6.0", False),
        ("1.7.0", "source", False),
    ],
)
def test_only_a_higher_version_is_newer(published_version, installed, newer):
    assert is_newer(published_version, installed) is newer


def test_versions_are_read_as_numbers():
    assert parse_version(" 1.7.0 ") == (1, 7, 0)
    assert parse_version("1.7.0.1") is None and parse_version("v1.7.0") is None


# --- The update file ----------------------------------------------------------------


def test_the_update_file_is_read():
    release = parse_release(published(), SITE)
    assert release.version == "9.0.0" and release.notes == "New things."
    assert release.size == len(EXE) and release.sha256 == hashlib.sha256(EXE).hexdigest()


@pytest.mark.parametrize(
    "change",
    [
        {"url": "https://example.org/SkyDeck.exe"},  # Another site may not offer files.
        {"url": "http://skydeck-copilot.vercel.app/SkyDeck.exe"},  # Not encrypted.
        {"url": "https://user:secret@skydeck-copilot.vercel.app/SkyDeck.exe"},
        {"url": "file:///C:/SkyDeck.exe"},
        {"sha256": "abc"},
        {"sha256": "z" * 64},
        {"size": 0},
        {"size": True},
        {"size": "21000000"},
        {"size": update.MAX_EXE_BYTES + 1},
    ],
)
def test_a_wrong_update_file_is_ignored(change):
    assert parse_release(published(**change), SITE) is None


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        "1.7.0",
        {},
        {"version": "9.0.0"},
        {**published(), "version": "nine"},
        {**published(), "notes": 5},
        {**published(), "windows": []},
    ],
)
def test_an_incomplete_update_file_is_ignored(data):
    assert parse_release(data, SITE) is None


def test_long_notes_are_cut():
    release = parse_release({**published(), "notes": "x" * 10_000}, SITE)
    assert len(release.notes) == update.MAX_NOTES


# --- Checking -----------------------------------------------------------------------


def test_a_check_finds_a_newer_version(tmp_path):
    u = updater(tmp_path)
    asyncio.run(u.check())
    assert u.newer and u.checked and u.error is None
    state = u.snapshot(here=True)
    assert state["latest"]["version"] == "9.0.0" and state["can_download"]
    assert not state["can_restart"]  # From source


def test_the_same_version_is_not_offered(tmp_path):
    u = updater(tmp_path, published("1.7.0"))
    asyncio.run(u.check())
    assert u.checked and not u.newer
    with pytest.raises(UpdateError, match="latest version"):
        asyncio.run(u.download())


@pytest.mark.parametrize(
    "fetch",
    [
        fake_fetch(None, 404),
        fake_fetch("<html>", 200),
        fake_fetch({**published(), "version": "x"}),
    ],
)
def test_a_failed_check_is_quiet(tmp_path, fetch):
    u = updater(tmp_path)
    u._fetch = fetch
    asyncio.run(u.check())  # Does not raise.
    assert not u.newer and not u.checked and u.error


def test_offline_is_quiet(tmp_path):
    async def offline(url, params, service):
        raise online.OnlineError("Can't reach the SkyDeck website.")

    u = updater(tmp_path)
    u._fetch = offline
    asyncio.run(u.check())
    assert u.error == "Can't reach the SkyDeck website." and not u.newer


def test_no_address_means_no_check(tmp_path):
    u = Updater(None, "1.7.0", [tmp_path], lambda: True)
    asyncio.run(u.check())
    assert u.error and not u.checked


def test_the_automatic_check_runs_only_when_on(tmp_path):
    found = []
    u = updater(tmp_path, found=lambda: found.append(True))
    u._wanted = lambda: False
    asyncio.run(u.tick())
    assert not u.checked and not found
    u._wanted = lambda: True
    asyncio.run(u.tick())
    assert u.checked and found == [True]


def test_each_version_is_offered_once_and_not_after_later(tmp_path):
    found = []
    u = updater(tmp_path, found=lambda: found.append(u.latest.version))
    asyncio.run(u.tick())
    asyncio.run(u.tick())  # The next day, the same version
    assert found == ["9.0.0"]
    u.later()
    assert u.snapshot(here=True)["dismissed"]
    u._fetch = fake_fetch(published("9.1.0"))
    asyncio.run(u.tick())  # A newer one is offered again.
    assert found == ["9.0.0", "9.1.0"] and not u.snapshot(here=True)["dismissed"]
    u.later()
    u.announced = None
    asyncio.run(u.tick())
    assert found == ["9.0.0", "9.1.0"]


def test_the_offer_waits_for_the_end_of_the_flight(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "BUSY_WAIT_S", 0)
    flying, found = [True, True, False], []
    u = updater(tmp_path, found=lambda: found.append(True), busy=lambda: flying.pop(0))
    asyncio.run(u.tick())
    assert found == [True] and flying == []


def test_it_checks_again_every_day(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "START_DELAY_S", 0)
    monkeypatch.setattr(update, "CHECK_EVERY_S", 0.01)
    u = updater(tmp_path)
    checks = []
    real = u.check

    async def counted():
        checks.append(True)
        await real()

    u.check = counted

    async def a_while():
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(u.run(), 0.3)

    asyncio.run(a_while())
    assert len(checks) > 3


# --- Cleaning up --------------------------------------------------------------------


def test_old_downloads_are_deleted_but_nothing_else(tmp_path):
    folder, other = tmp_path / "updates", tmp_path / "Downloads"
    folder.mkdir()
    other.mkdir()
    old = [folder / "SkyDeck-1.6.0.exe", folder / "SkyDeck-9.0.0.exe.part"]
    kept = [
        folder / "SkyDeck-1.7.0.exe",  # The running one
        folder / "SkyDeck.exe",
        folder / "SkyDeck (1).exe",
        folder / "SkyDeck-notes.txt",
        folder / "MySkyDeck-1.6.0.exe",
        other / "SkyDeck-1.5.0.exe",  # Not a folder of SkyDeck
    ]
    for path in old + kept:
        path.write_bytes(b"x")
    u = updater(tmp_path, exe=folder / "SkyDeck-1.7.0.exe")
    u.folders = [folder, tmp_path / "missing"]
    assert sorted(u.clean()) == sorted(old)
    assert all(p.exists() for p in kept) and not any(p.exists() for p in old)


def test_cleaning_up_runs_at_the_start(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "START_DELAY_S", 0)
    leftover = tmp_path / "updates/SkyDeck-1.6.0.exe"
    leftover.parent.mkdir()
    leftover.write_bytes(b"x")
    u = updater(tmp_path)
    u._wanted = lambda: False

    async def start():
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(u.run(), 0.2)

    asyncio.run(start())
    assert not leftover.exists()


# --- Downloading --------------------------------------------------------------------


def test_a_good_download_is_kept(tmp_path):
    u = updater(tmp_path)
    asyncio.run(u.check())
    asyncio.run(u.download())
    assert u.state == "ready" and u.received == len(EXE)
    assert u.path == tmp_path / "updates/SkyDeck-9.0.0.exe" and u.path.read_bytes() == EXE
    assert not list((tmp_path / "updates").glob("*.part"))


def test_a_bad_checksum_deletes_the_download(tmp_path):
    u = updater(tmp_path, body=b"MZ something else, from somewhere else")
    asyncio.run(u.check())
    asyncio.run(u.download())  # Does not raise.
    assert u.state == "failed" and "damaged" in u.download_error
    assert list((tmp_path / "updates").iterdir()) == []


def test_a_file_changed_on_the_disk_is_refused(tmp_path):
    def sneaky(url, target, max_bytes, progress=None):
        target.write_bytes(EXE + b"!")  # Right checksum reported, wrong bytes written.
        return hashlib.sha256(EXE).hexdigest()

    u = updater(tmp_path)
    u._download = sneaky
    asyncio.run(u.check())
    asyncio.run(u.download())
    assert u.state == "failed" and list((tmp_path / "updates").iterdir()) == []


def test_a_failed_download_is_quiet(tmp_path):
    u = updater(tmp_path)
    u._download = online.download  # Blocked in tests, like a PC without internet.
    asyncio.run(u.check())
    asyncio.run(u.download())
    assert u.state == "failed" and "internet" in u.download_error


def test_a_read_only_folder_is_skipped(tmp_path):
    blocked = tmp_path / "Program Files"
    blocked.write_text("a file, so nothing can be written below it")
    u = updater(tmp_path)
    u.folders = [blocked, tmp_path / "updates"]
    asyncio.run(u.check())
    asyncio.run(u.download())
    assert u.state == "ready" and u.path.parent == tmp_path / "updates"


# --- Restarting ---------------------------------------------------------------------


def test_the_restart_script_swaps_and_starts(tmp_path):
    script = update.restart_script(
        tmp_path / "SkyDeck-9.0.0.exe", tmp_path / "SkyDeck.exe", ["--https", "--lan-ip", "1%2"]
    )
    assert f'move /y "{tmp_path / "SkyDeck-9.0.0.exe"}" "{tmp_path / "SkyDeck.exe"}"' in script
    assert f'start "" "{tmp_path / "SkyDeck.exe"}" --https --lan-ip 1%%2' in script
    assert script.isascii() and "\r\n" in script


def test_the_restart_opens_no_second_tab():
    assert update.restart_args(["--https"]) == ["--https", "--no-open"]
    assert update.restart_args(["--open"]) == ["--open"]


def test_the_new_exe_starts_afresh(monkeypatch):
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", r"C:\Temp\_MEI123")
    monkeypatch.setenv("_MEIPASS2", r"C:\Temp\_MEI123")
    environment = update.fresh_environment()
    assert environment["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert not any(k.upper().startswith(("_PYI", "_MEI")) for k in environment)
    assert "PATH" in {k.upper() for k in environment}


def test_restart_needs_the_exe_and_a_checked_download(tmp_path):
    u = updater(tmp_path)
    with pytest.raises(UpdateError, match="source"):
        u.restart([], lambda: None)
    u.exe = tmp_path / "SkyDeck.exe"
    with pytest.raises(UpdateError, match="Download"):
        u.restart([], lambda: None)


def test_restart_starts_the_script_and_stops(tmp_path, monkeypatch):
    started, stopped = [], []
    monkeypatch.setattr(
        update.subprocess, "Popen", lambda args, **kw: started.append(args) or kw["env"]
    )
    monkeypatch.setattr(update.tempfile, "gettempdir", lambda: str(tmp_path))
    u = updater(tmp_path, exe=tmp_path / "SkyDeck.exe")
    asyncio.run(u.check())
    asyncio.run(u.download())
    u.restart(["--https"], lambda: stopped.append(True))
    [[cmd, flag, script]] = started
    assert (cmd, flag) == ("cmd", "/c") and stopped == [True]
    assert "SkyDeck-9.0.0.exe" in (tmp_path / script).read_text()


def test_restart_refuses_a_damaged_file(tmp_path, monkeypatch):
    monkeypatch.setattr(update.subprocess, "Popen", lambda *a, **kw: pytest.fail("started"))
    u = updater(tmp_path, exe=tmp_path / "SkyDeck.exe")
    asyncio.run(u.check())
    asyncio.run(u.download())
    u.path.write_bytes(b"changed afterwards")
    with pytest.raises(UpdateError, match="damaged"):
        u.restart([], lambda: pytest.fail("stopped"))
    assert u.state == "failed"


# --- Over HTTP ----------------------------------------------------------------------


def client(tmp_path, address="127.0.0.1"):
    app = create_app(
        lambda s, st: MockSource(s, st),
        mock=True,
        update_url=SITE,
        update_folder=tmp_path / "updates",
    )
    app.state.updater._fetch = fake_fetch(published())
    app.state.updater._download = fake_download(EXE)
    made = TestClient(app, base_url="http://localhost:8420", client=(address, 5000))
    return made if address == "127.0.0.1" else connect_device(made)


def test_update_over_http_on_the_pc(tmp_path):
    with client(tmp_path) as c:
        assert c.get("/api/update").json()["installed"] == __version__
        state = c.post("/api/update/check").json()
        assert state["newer"] and state["latest"]["version"] == "9.0.0"
        state = c.post("/api/update/download").json()
        assert state["download"]["state"] == "ready"
        assert (tmp_path / "updates/SkyDeck-9.0.0.exe").read_bytes() == EXE
        # From source, SkyDeck cannot restart into an .exe.
        assert c.post("/api/update/restart").status_code == 409
        assert c.post("/api/update/later").json()["dismissed"] is True
        assert c.get("/api/update").json()["in_flight"] is False


def test_automatic_updates_can_be_turned_off_on_the_pc(tmp_path):
    with client(tmp_path) as c:
        assert c.get("/api/settings").json()["auto_update"] is True
        assert c.patch("/api/settings", json={"auto_update": False}).json()["auto_update"] is False
        assert c.get("/api/update").json()["auto"] is False


def test_only_the_pc_updates(tmp_path):
    with client(tmp_path, "192.168.1.50") as c:
        state = c.get("/api/update").json()
        assert not state["can_download"] and not state["can_restart"]
        for path in ("check", "download", "restart", "folder", "later"):
            assert c.post(f"/api/update/{path}").status_code == 403
        assert c.patch("/api/settings", json={"auto_update": False}).status_code == 403
