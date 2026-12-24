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
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skydeck.flight.landing import Landing
from skydeck.flight.plan import AIRLINES, FlightPlan
from skydeck.flight.tracker import FlightRecord
from skydeck.settings import Settings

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
)

CSV_COLUMNS = (
    "started_at", "airline", "callsign", "aircraft", "departure", "arrival",
    "block_min", "air_min", "distance_nm", "fuel_used_kg",
    "max_alt_ft", "landing_fpm", "landing_score",
)  # fmt: skip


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
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError(f"{path} was created by a newer version of SkyDeck")
        for number, script in enumerate(MIGRATIONS[version:], version + 1):
            db.executescript(f"BEGIN; {script} PRAGMA user_version = {number}; COMMIT;")
        return db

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

    def load_pin(self) -> str | None:
        """Return the hash of the control PIN."""
        row = self._db.execute("SELECT pin_hash FROM access").fetchone()
        return row["pin_hash"] if row else None

    def logbook(self) -> dict[str, Any]:
        """Return totals, flights and landings, newest first."""
        flights = self._db.execute(
            """SELECT f.*, l.fpm AS landing_fpm, l.score AS landing_score, l.label AS landing_label
               FROM flights f LEFT JOIN landings l
               ON l.id = (SELECT MAX(id) FROM landings WHERE flight_id = f.id)
               ORDER BY f.started_at DESC, f.rowid DESC"""
        ).fetchall()
        landings = self._db.execute(
            """SELECT l.*, f.aircraft FROM landings l JOIN flights f ON f.id = l.flight_id
               ORDER BY l.id DESC LIMIT 200"""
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
            "flights": [{**dict(f), "complete": bool(f["complete"])} for f in flights],
            "landings": [dict(row) for row in landings],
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
