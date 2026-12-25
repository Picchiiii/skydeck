"""Backups: what they contain, and what may be restored by whom."""

import sqlite3
import time
from datetime import date

import pytest
from conftest import connect_device
from fastapi.testclient import TestClient

from skydeck.app import create_app
from skydeck.backup import KEEP, Backups
from skydeck.flight.recording import pack
from skydeck.settings import Settings
from skydeck.sim.mock import MockSource
from skydeck.storage import BACKED_UP, MIGRATIONS, NOT_BACKED_UP, BackupError, Storage

PIN_HASH = "scrypt-secret-hash"


def add_flight(path, flight_id="f1"):
    """Write a flight straight into a database that SkyDeck has created."""
    with sqlite3.connect(path) as db:
        db.execute(
            "INSERT INTO flights (id, started_at, aircraft, departure, arrival, block_s, air_s,"
            " distance_nm, fuel_used_kg, max_alt_ft, complete)"
            " VALUES (?, '2026-03-01T10:00:00+00:00', 'A320', 'VIDP', 'VABB', 9000, 7200, 620,"
            " 4000, 36000, 1)",
            (flight_id,),
        )
    db.close()


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "skydeck.sqlite3"
    Storage(path).close()
    add_flight(path)
    return path


@pytest.fixture
def storage(database):
    store = Storage(database)
    store.save_pin(PIN_HASH)
    store.save_settings(Settings(reserve_kg=1234))
    yield store
    store.close()


def run(storage, function, *args):
    return storage.submit(lambda: function(*args)).result()


def test_a_backup_has_the_flights_but_no_trace_of_the_pin(storage, tmp_path):
    target = tmp_path / "a.skydeck"
    run(storage, storage.write_backup, target)
    assert PIN_HASH.encode() not in target.read_bytes()
    assert run(storage, storage.load_pin) == PIN_HASH  # still set here
    content = run(storage, storage.read_backup, target)
    assert len(content["flights"][1]) == 1 and "access" not in content
    assert [p.name for p in tmp_path.glob("*.part")] == []


def test_restore_goes_back_and_keeps_the_pin(storage, tmp_path):
    backups = Backups(storage, tmp_path / "backups")
    target = tmp_path / "a.skydeck"
    run(storage, storage.write_backup, target)
    storage.save_settings(Settings(reserve_kg=1))
    storage._write("DELETE FROM flights", ())
    assert not run(storage, storage.has_flights)
    assert run(storage, backups.restore, target) == 1
    assert run(storage, storage.load_settings).reserve_kg == 1234
    assert run(storage, storage.load_pin) == PIN_HASH
    [safety] = run(storage, backups.list)  # The state from before can be restored as well.
    assert safety["before_restore"]
    assert run(storage, backups.restore, backups.find(safety["name"])) == 0


def test_daily_backup(storage, tmp_path):
    backups = Backups(storage, tmp_path / "backups")
    for day in range(1, 13):
        (tmp_path / "backups").mkdir(exist_ok=True)
        (tmp_path / "backups" / f"skydeck-2026-01-{day:02}.skydeck").write_bytes(b"old")
    run(storage, backups.make_daily)
    names = [b["name"] for b in run(storage, backups.list)]
    assert len(names) == KEEP["skydeck-"] and f"skydeck-{date.today()}.skydeck" in names
    before = [p.stat().st_mtime_ns for p in (tmp_path / "backups").iterdir()]
    run(storage, backups.make_daily)  # once a day is enough
    assert [p.stat().st_mtime_ns for p in (tmp_path / "backups").iterdir()] == before
    assert backups.find("../skydeck.sqlite3") is None


def test_an_empty_logbook_never_replaces_good_backups(tmp_path):
    store = Storage(":memory:")
    run(store, Backups(store, tmp_path / "b").make_daily)
    assert not (tmp_path / "b").exists()
    store.close()


def test_a_backup_from_an_older_version_is_upgraded(storage, tmp_path):
    old = tmp_path / "old.skydeck"
    with sqlite3.connect(old) as db:
        for script in MIGRATIONS[:2]:
            db.executescript(script)
        db.execute("PRAGMA user_version = 2")
    db.close()
    add_flight(old, "ancient")
    assert run(storage, storage.replace_content, run(storage, storage.read_backup, old)) == 1
    assert run(storage, storage.logbook)["flights"][0]["id"] == "ancient"


def broken(tmp_path, kind):
    path = tmp_path / f"{kind}.skydeck"
    if kind == "text":
        path.write_text("This is not a database. " * 100)
        return path
    if kind == "empty":
        path.write_bytes(b"")
        return path
    Storage(path).close()
    with sqlite3.connect(path) as db:
        if kind == "newer":
            db.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")
        elif kind == "trigger":
            db.execute("CREATE TRIGGER t AFTER INSERT ON flights BEGIN DELETE FROM flights; END")
        elif kind == "settings":
            db.execute("INSERT INTO settings VALUES (1, '{\"bank_limit_deg\": 900}')")
        elif kind == "orphan":
            db.execute("INSERT INTO recordings VALUES ('nobody', 1, x'00')")
    db.close()
    return path


@pytest.mark.parametrize("kind", ["text", "empty", "newer", "trigger", "settings", "orphan"])
def test_unusable_files_change_nothing(storage, tmp_path, kind):
    source = broken(tmp_path, kind)
    with pytest.raises(BackupError):
        run(storage, Backups(storage, None).restore, source)
    assert run(storage, storage.has_flights)
    assert run(storage, storage.load_settings).reserve_kg == 1234


def test_old_recordings_are_judged_once(flown):
    book = flown[0]
    [flight] = book.submit(book.logbook).result()["flights"]
    assert book.submit(book.logbook).result()["landings"][0]["approach_stable_ft"] == 1000
    book._write("DELETE FROM approaches", ())
    assert book.submit(book.logbook).result()["landings"][0]["approach_stable_ft"] is None
    book.submit(book.judge_approaches).result()
    assert book.submit(book.logbook).result()["landings"][0]["approach_stable_ft"] == 1000
    # A recording that cannot be read must not stop the others.
    data = book.submit(lambda: book.recording(flight["id"])).result()
    book._write("UPDATE recordings SET data = ?", (pack({"t": []}),))
    book._write("DELETE FROM approaches", ())
    book.submit(book.judge_approaches).result()
    book._write("UPDATE recordings SET data = ?", (data,))
    book.submit(book.judge_approaches).result()


# --- Over HTTP --------------------------------------------------------------------


def client(database, backups, address="127.0.0.1", **options):
    app = create_app(
        lambda s, st: MockSource(s, st, **options), mock=True, database=database, backups=backups
    )
    made = TestClient(app, base_url="http://localhost:8420", client=(address, 5000))
    return made if address == "127.0.0.1" else connect_device(made)


def test_backup_and_restore_over_http(database, tmp_path):
    with client(database, tmp_path / "backups") as c:
        [daily] = c.get("/api/backups").json()["automatic"]
        assert c.get("/api/backups").json()["folder"] == str(tmp_path / "backups")
        c.patch("/api/settings", json={"reserve_kg": 777, "virtual_airlines": {"ABC": "Mine"}})
        c.post("/api/roster", json={"date": "2026-03-01", "origin": "VIDP", "destination": "VABB"})
        download = c.get("/api/backup")
        assert f"skydeck-{date.today()}.skydeck" in download.headers["content-disposition"]

        # Back to the morning: the changes are gone at once, without a restart.
        assert c.post(f"/api/backups/{daily['name']}/restore").json() == {"flights": 1}
        assert c.get("/api/settings").json()["reserve_kg"] is None
        assert c.get("/api/roster").json()["duties"] == []

        # And forward again, from the downloaded file.
        assert c.put("/api/backup", content=download.content).json() == {"flights": 1}
        settings = c.get("/api/settings").json()
        assert (settings["reserve_kg"], settings["virtual_airlines"]) == (777, {"ABC": "Mine"})
        assert len(c.get("/api/roster").json()["duties"]) == 1

        assert c.put("/api/backup", content=b"nonsense").status_code == 422
        assert c.post("/api/backups/missing.skydeck/restore").status_code == 404
        career = c.get("/api/career").json()
        assert career[0]["flights"] == 1 and career[0]["hours"] == 2


def test_only_the_pc_restores(database, tmp_path):
    with client(database, tmp_path / "backups", "192.168.1.50") as c:
        state = c.get("/api/backups").json()
        assert (state["can_restore"], state["folder"]) == (False, None)
        name = state["automatic"][0]["name"]
        assert c.post(f"/api/backups/{name}/restore").status_code == 403
        assert c.put("/api/backup", content=b"x").status_code == 403


def test_no_restore_during_a_flight(database, tmp_path):
    with client(database, tmp_path / "backups", start="cruise") as c:
        for _ in range(50):
            if c.app.state.hub.tracker.in_flight:
                break
            time.sleep(0.05)
        name = c.get("/api/backups").json()["automatic"][0]["name"]
        response = c.post(f"/api/backups/{name}/restore")
        assert response.status_code == 409 and "Finish your flight" in response.json()["detail"]


def test_every_table_is_either_backed_up_or_left_out_on_purpose(storage):
    sql = "SELECT name FROM sqlite_master WHERE type = 'table'"
    tables = {row[0] for row in run(storage, lambda: storage._db.execute(sql).fetchall())}
    assert tables == {*BACKED_UP, *NOT_BACKED_UP}
