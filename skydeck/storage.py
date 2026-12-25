"""SQLite storage for flights, landings and settings.

All database work runs on one worker thread. The event loop never waits for the
disk, and SQLite is never used from two threads at once.
"""

from __future__ import annotations

import csv
import io
import logging
import os
import sqlite3
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from skydeck.flight.approach import assess_approach
from skydeck.flight.career import careers
from skydeck.flight.landing import Landing
from skydeck.flight.plan import AIRLINES, FlightPlan
from skydeck.flight.recording import Columns, pack, unpack
from skydeck.flight.roster import Duty, operation, operation_name
from skydeck.flight.tracker import FlightRecord
from skydeck.settings import Settings
from skydeck.simtest import Results

log = logging.getLogger(__name__)

# Each entry upgrades the database by one version. Never change an old entry.
MIGRATIONS = (
    """
CREATE TABLE flights (
    id TEXT PRIMARY KEY, started_at TEXT NOT NULL, aircraft TEXT, departure TEXT, arrival TEXT,
    block_s REAL NOT NULL, air_s REAL NOT NULL, distance_nm REAL NOT NULL,
    fuel_used_kg REAL NOT NULL, max_alt_ft REAL NOT NULL, complete INTEGER NOT NULL
);
CREATE TABLE landings (
    id INTEGER PRIMARY KEY, flight_id TEXT NOT NULL REFERENCES flights(id), at TEXT NOT NULL,
    airport TEXT, fpm INTEGER NOT NULL, g_force REAL NOT NULL, pitch_deg REAL, bank_deg REAL,
    ias_kt REAL, gs_kt REAL, headwind_kt REAL, crosswind_kt REAL, bounces INTEGER NOT NULL,
    score INTEGER NOT NULL, label TEXT NOT NULL
);
CREATE TABLE settings (id INTEGER PRIMARY KEY CHECK (id = 1), value TEXT NOT NULL);
""",
    """
ALTER TABLE flights ADD COLUMN airline TEXT;
ALTER TABLE flights ADD COLUMN callsign TEXT;
CREATE TABLE plan (
    id INTEGER PRIMARY KEY CHECK (id = 1), current TEXT, finished_id TEXT
);
""",
    "CREATE TABLE access (id INTEGER PRIMARY KEY CHECK (id = 1), pin_hash TEXT);",
    """
CREATE TABLE recordings (
    flight_id TEXT PRIMARY KEY REFERENCES flights(id), samples INTEGER NOT NULL, data BLOB NOT NULL
);
CREATE TABLE roster (id TEXT PRIMARY KEY, value TEXT NOT NULL);
ALTER TABLE flights ADD COLUMN virtual_airline TEXT;
""",
    "CREATE TABLE simtest (id INTEGER PRIMARY KEY CHECK (id = 1), value TEXT NOT NULL);",
    """
CREATE TABLE approaches (flight_id TEXT PRIMARY KEY REFERENCES flights(id), stable_ft INTEGER);
""",
    "CREATE TABLE pc (id INTEGER PRIMARY KEY CHECK (id = 1), name TEXT NOT NULL);",
)

# What a backup contains, in an order that respects references. The PIN is left out on
# purpose, and so are the plan, the results of the guided test and the id of the PC.
BACKED_UP = ("flights", "landings", "recordings", "approaches", "roster", "settings")
NOT_BACKED_UP = ("access", "plan", "simtest", "pc")

LANDINGS_SHOWN = 1_000

CSV_COLUMNS = (
    "started_at", "operation_name", "airline", "callsign", "aircraft", "departure", "arrival",
    "block_min", "air_min", "distance_nm", "fuel_used_kg",
    "max_alt_ft", "landing_fpm", "landing_score",
)  # fmt: skip


Content = dict[str, tuple[list[str], list[tuple[Any, ...]]]]  # table to columns and rows


class BackupError(Exception):
    """A file cannot be restored. The message is for the user."""


def data_dir() -> Path:
    """Return the folder for user data."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "SkyDeck"


class Storage:
    """The database. Implements ``FlightStore``."""

    def __init__(self, path: Path | str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._worker = ThreadPoolExecutor(1, thread_name_prefix="Storage")
        self._db: sqlite3.Connection = self._worker.submit(self._open, path).result()

    @staticmethod
    def _open(path: Path | str) -> sqlite3.Connection:
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        Storage._migrate(db, path)
        return db

    @staticmethod
    def _migrate(db: sqlite3.Connection, path: Path | str) -> None:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError(f"{path} was created by a newer version of SkyDeck")
        for number, script in enumerate(MIGRATIONS[version:], version + 1):
            db.executescript(f"BEGIN; {script} PRAGMA user_version = {number}; COMMIT;")

    def close(self) -> None:
        """Finish pending writes and close the database."""
        self._worker.submit(self._db.close)
        self._worker.shutdown()

    def _write(self, sql: str, values: Any) -> None:
        def run() -> None:
            with self._db:
                self._db.execute(sql, values)

        self._worker.submit(run).add_done_callback(self._report)

    @staticmethod
    def _report(result: Future[None]) -> None:
        if error := result.exception():
            log.error("Could not save to the database", exc_info=error)

    def submit(self, function: Callable[[], Any]) -> Future[Any]:
        """Run a read method of this class on the worker thread."""
        return self._worker.submit(function)

    # --- Writing (returns at once) --------------------------------------------

    def save_flight(self, flight: FlightRecord) -> None:
        """Insert or update a flight."""
        values = asdict(flight)
        names = ", ".join(values)
        marks = ", ".join(f":{name}" for name in values)
        updates = ", ".join(f"{name} = excluded.{name}" for name in values if name != "id")
        self._write(
            f"INSERT INTO flights ({names}) VALUES ({marks})"
            f" ON CONFLICT(id) DO UPDATE SET {updates}",
            values,
        )

    def save_landing(self, flight_id: str, airport: str | None, landing: Landing) -> None:
        """Add a landing."""
        values = {
            "flight_id": flight_id,
            "airport": airport,
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            **asdict(landing),
        }
        marks = ", ".join(f":{name}" for name in values)
        self._write(f"INSERT INTO landings ({', '.join(values)}) VALUES ({marks})", values)

    def save_recording(self, flight_id: str, columns: Columns) -> None:
        """Insert or replace the recording of a saved flight."""

        def run() -> None:
            # Compressing takes a moment, so it happens on this thread too.
            with self._db:
                self._db.execute(
                    "INSERT OR REPLACE INTO recordings VALUES (?, ?, ?)",
                    (flight_id, len(columns["t"]), pack(columns)),
                )
            self._judge(flight_id, columns)  # Separate, so that a fault here loses nothing.

        self._worker.submit(run).add_done_callback(self._report)

    def _judge(self, flight_id: str, columns: Columns) -> None:
        approach = assess_approach(columns)
        stable = (approach["stable_from_ft"] or 0) if approach else None
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO approaches VALUES (?, ?)", (flight_id, stable))

    def judge_approaches(self) -> None:
        """Judge recordings from versions that did not store the result."""
        missing = self._db.execute(
            "SELECT flight_id FROM recordings EXCEPT SELECT flight_id FROM approaches"
        ).fetchall()
        for (flight_id,) in missing:
            try:
                self._judge(flight_id, unpack(self.recording(flight_id) or b""))
            except (OSError, EOFError, ValueError, LookupError, TypeError):
                log.warning("The recording of flight %s cannot be read", flight_id)

    def save_duty(self, duty: Duty) -> None:
        """Insert or update a roster entry."""
        self._write(
            "INSERT INTO roster VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET value = excluded.value",
            (duty.id, duty.model_dump_json()),
        )

    def delete_duty(self, duty_id: str) -> None:
        """Remove a roster entry."""
        self._write("DELETE FROM roster WHERE id = ?", (duty_id,))

    def set_operation(self, flight_id: str, code: str | None) -> None:
        """Choose who a flight counts for: a code, "" for personal or None for automatic."""
        self._write("UPDATE flights SET virtual_airline = ? WHERE id = ?", (code, flight_id))

    def keep_operation(self, flight_id: str, code: str) -> None:
        """Remember who a flight was for before its roster entry goes away."""
        self._write(
            "UPDATE flights SET virtual_airline = ? WHERE id = ? AND virtual_airline IS NULL",
            (code, flight_id),
        )

    def save_settings(self, settings: Settings) -> None:
        """Replace the settings."""
        self._write("INSERT OR REPLACE INTO settings VALUES (1, ?)", (settings.model_dump_json(),))

    def save_plan(self, plan: FlightPlan | None, finished_id: str | None) -> None:
        """Remember the plan, so that it survives a restart."""
        self._write(
            "INSERT OR REPLACE INTO plan VALUES (1, ?, ?)",
            (plan.model_dump_json() if plan else None, finished_id),
        )

    def save_pin(self, pin_hash: str | None) -> None:
        """Store the hash of the control PIN."""
        self._write("INSERT OR REPLACE INTO access VALUES (1, ?)", (pin_hash,))

    def save_simtest(self, results: Results) -> None:
        """Replace the results of the test in the simulator."""
        self._write("INSERT OR REPLACE INTO simtest VALUES (1, ?)", (results.model_dump_json(),))

    # --- Reading (call through ``submit``) ------------------------------------

    def load_settings(self) -> Settings:
        """Return the saved settings, or the defaults."""
        row = self._db.execute("SELECT value FROM settings").fetchone()
        if row is None:
            return Settings()
        try:
            return Settings.model_validate_json(row["value"])
        except ValueError:
            log.exception("Saved settings are not valid; using the defaults")
            return Settings()

    def load_plan(self) -> tuple[FlightPlan | None, str | None]:
        """Return the current plan and the id of the last finished one."""
        row = self._db.execute("SELECT current, finished_id FROM plan").fetchone()
        if row is None:
            return None, None
        try:
            plan = FlightPlan.model_validate_json(row["current"]) if row["current"] else None
        except ValueError:
            log.exception("The saved plan is not valid; ignoring it")
            plan = None
        return plan, row["finished_id"]

    def load_simtest(self) -> Results:
        """Return the results of the test in the simulator."""
        row = self._db.execute("SELECT value FROM simtest").fetchone()
        try:
            return Results.model_validate_json(row["value"]) if row else Results()
        except ValueError:
            log.exception("The saved test results are not valid; starting again")
            return Results()

    def load_pin(self) -> str | None:
        """Return the hash of the control PIN."""
        row = self._db.execute("SELECT pin_hash FROM access").fetchone()
        return row["pin_hash"] if row else None

    def pc_id(self) -> str:
        """Return a random id, by which the app recognises this PC at any address."""
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO pc VALUES (1, ?)", (uuid.uuid4().hex,))
        return self._db.execute("SELECT name FROM pc").fetchone()["name"]

    def load_roster(self) -> list[Duty]:
        """Return all roster entries in the order they were added."""
        duties = []
        for row in self._db.execute("SELECT value FROM roster ORDER BY rowid"):
            try:
                duties.append(Duty.model_validate_json(row["value"]))
            except ValueError:
                log.exception("A saved roster entry is not valid; ignoring it")
        return duties

    def has_flights(self) -> bool:
        """Return whether the logbook has any flight."""
        return self._db.execute("SELECT 1 FROM flights LIMIT 1").fetchone() is not None

    def career(self) -> list[dict[str, Any]]:
        """Return rank, streaks and achievements, over all flights and by airline."""
        book = self.logbook(landings=-1)
        return careers(book["flights"], book["landings"], date.today())

    def recording(self, flight_id: str) -> bytes | None:
        """Return the packed recording of a flight."""
        row = self._db.execute(
            "SELECT data FROM recordings WHERE flight_id = ?", (flight_id,)
        ).fetchone()
        return row["data"] if row else None

    def flight(self, flight_id: str) -> dict[str, Any] | None:
        """Return one flight of the logbook."""
        return next((f for f in self.logbook()["flights"] if f["id"] == flight_id), None)

    def flown_routes(self) -> list[dict[str, Any]]:
        """Return every pair of airports flown between, with the number of flights."""
        rows = self._db.execute(
            """SELECT departure, arrival, COUNT(*) AS flights FROM flights
               WHERE departure IS NOT NULL AND arrival IS NOT NULL AND departure != arrival
               GROUP BY departure, arrival"""
        )
        return [dict(row) for row in rows]

    def logbook(self, landings: int = LANDINGS_SHOWN) -> dict[str, Any]:
        """Return totals, flights and landings, newest first.

        Args:
            landings: Highest number of landings, or -1 for all.
        """
        names = self.load_settings().virtual_airlines
        duties = {duty.flight_id: duty for duty in self.load_roster() if duty.flight_id}

        def with_operation(flight: sqlite3.Row) -> dict[str, Any]:
            chosen = flight["virtual_airline"]
            code = operation(flight["airline"], duties.get(flight["id"]), chosen, names)
            return {
                **dict(flight),
                "complete": bool(flight["complete"]),
                "recorded": bool(flight["recorded"]),
                "rostered": flight["id"] in duties,
                "operation": code,
                "operation_name": operation_name(code, names),
            }

        flights = self._db.execute(
            """SELECT f.*, l.fpm AS landing_fpm, l.score AS landing_score, l.label AS landing_label,
                      EXISTS (SELECT 1 FROM recordings WHERE flight_id = f.id) AS recorded
               FROM flights f LEFT JOIN landings l
               ON l.id = (SELECT MAX(id) FROM landings WHERE flight_id = f.id)
               ORDER BY f.started_at DESC, f.rowid DESC"""
        ).fetchall()
        # Only the last approach of a flight is judged.
        shown = self._db.execute(
            """SELECT l.*, f.aircraft, a.stable_ft AS approach_stable_ft
               FROM landings l JOIN flights f ON f.id = l.flight_id
               LEFT JOIN approaches a ON a.flight_id = l.flight_id
                    AND l.id = (SELECT MAX(id) FROM landings WHERE flight_id = l.flight_id)
               ORDER BY l.id DESC LIMIT ?""",
            (landings,),
        ).fetchall()
        totals = self._db.execute(
            """SELECT COUNT(*) AS flights, COALESCE(SUM(air_s), 0) AS air_s,
                      COALESCE(SUM(distance_nm), 0) AS distance_nm FROM flights"""
        ).fetchone()
        airports = self._db.execute(
            """SELECT COUNT(*) FROM (SELECT departure AS a FROM flights UNION
               SELECT airport FROM landings) WHERE a IS NOT NULL"""
        ).fetchone()[0]
        favourite = self._db.execute(
            """SELECT aircraft FROM flights WHERE aircraft IS NOT NULL
               GROUP BY aircraft ORDER BY SUM(air_s) DESC LIMIT 1"""
        ).fetchone()
        airlines = self._db.execute(
            """SELECT airline, COUNT(*) AS flights, SUM(air_s) AS air_s,
                      SUM(distance_nm) AS distance_nm
               FROM flights WHERE airline IS NOT NULL GROUP BY airline ORDER BY SUM(air_s) DESC"""
        ).fetchall()
        return {
            "airlines": [
                {**dict(a), "name": AIRLINES.get(a["airline"], a["airline"])} for a in airlines
            ],
            "totals": {
                **dict(totals),
                "airports": airports,
                "favourite_aircraft": favourite["aircraft"] if favourite else None,
            },
            "flights": [with_operation(flight) for flight in flights],
            "landings": [dict(row) for row in shown],
        }

    def logbook_csv(self) -> str:
        """Return all flights as CSV."""
        out = io.StringIO()
        writer = csv.DictWriter(out, CSV_COLUMNS, extrasaction="ignore", lineterminator="\r\n")
        writer.writeheader()
        for flight in self.logbook()["flights"]:
            flight["block_min"] = round(flight["block_s"] / 60)
            flight["air_min"] = round(flight["air_s"] / 60)
            for name in ("distance_nm", "fuel_used_kg", "max_alt_ft"):
                flight[name] = round(flight[name])
            writer.writerow(flight)
        return out.getvalue()

    # --- Backups (call through ``submit``) ------------------------------------

    def write_backup(self, target: Path) -> None:
        """Write logbook, roster and settings to a file."""
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        part.unlink(missing_ok=True)
        try:
            self._db.execute("VACUUM INTO ?", (str(part),))
            with closing(sqlite3.connect(part)) as copy:
                copy.execute("PRAGMA secure_delete = ON")
                with copy:
                    for table in NOT_BACKED_UP:
                        copy.execute(f"DELETE FROM {table}")
                copy.execute("VACUUM")  # Leaves no trace of the PIN in unused pages.
            part.replace(target)
        finally:
            part.unlink(missing_ok=True)

    def read_backup(self, source: Path) -> Content:
        """Read and check a backup. Raises BackupError if it is not usable."""
        with closing(sqlite3.connect(":memory:")) as copy:
            copy.execute("PRAGMA trusted_schema = OFF")  # The file may come from anywhere.
            try:
                with closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as file:
                    file.backup(copy)
                if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise BackupError("This backup is damaged")
                version = copy.execute("PRAGMA user_version").fetchone()[0]
                if version > len(MIGRATIONS):
                    raise BackupError("This backup is from a newer version of SkyDeck")
                odd = copy.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type NOT IN ('table', 'index')"
                ).fetchone()[0]
                if odd or version < 1:
                    raise BackupError("This file is not a SkyDeck backup")
                self._migrate(copy, source)
                content: Content = {}
                for table in BACKED_UP:
                    # The names come from this database, never from the file.
                    names = [row["name"] for row in self._db.execute(f"PRAGMA table_info({table})")]
                    rows = copy.execute(f"SELECT {', '.join(names)} FROM {table} ORDER BY rowid")
                    content[table] = (names, rows.fetchall())
            except sqlite3.Error as error:
                raise BackupError("This file is not a SkyDeck backup") from error
        for _, value in content["settings"][1]:
            try:
                Settings.model_validate_json(value)
            except ValueError as error:
                raise BackupError("The settings in this backup cannot be read") from error
        return content

    def replace_content(self, content: Content) -> int:
        """Replace logbook, roster and settings, or nothing at all; return the flights."""
        try:
            with self._db:
                for table in reversed(BACKED_UP):
                    self._db.execute(f"DELETE FROM {table}")
                for table, (names, rows) in content.items():
                    marks = ", ".join("?" * len(names))
                    self._db.executemany(
                        f"INSERT INTO {table} ({', '.join(names)}) VALUES ({marks})", rows
                    )
        except sqlite3.IntegrityError as error:
            raise BackupError("This backup is damaged") from error
        self.judge_approaches()
        return len(content["flights"][1])
