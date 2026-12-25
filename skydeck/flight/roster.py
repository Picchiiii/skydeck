"""The roster: which flights to fly, for whom, and which are done."""

from __future__ import annotations

import datetime as dt
import random
import tomllib
import uuid
from collections.abc import Callable, Collection, Iterable, Sequence
from typing import Any, Protocol

from pydantic import BaseModel

from skydeck.flight.geo import Airport, Airports, distance_nm
from skydeck.sim.simvars import DATA_DIR

PERSONAL = "Personal"
MATCH_DAYS = 7
SHORTEST_NM = 80.0
CRUISE_KT = 430.0
EXTRA_MIN = 25  # climb, approach and detours

NETWORKS: dict[str, dict[str, str]] = tomllib.loads(
    (DATA_DIR / "networks.toml").read_text(encoding="utf-8")
)
INDIA = {"VA", "VE", "VI", "VO"}
ONE_LETTER_COUNTRIES = "CKY"


class Flown(Protocol):
    """What the roster needs to know about a flight in the logbook."""

    id: str
    departure: str | None
    arrival: str | None
    airline: str | None
    callsign: str | None


class Duty(BaseModel):
    """One flight on the roster. ``virtual_airline`` is empty for personal flights."""

    id: str
    date: dt.date
    virtual_airline: str = ""
    callsign: str = ""
    origin: str
    destination: str
    aircraft: str = ""
    distance_nm: float
    minutes: int  # estimate
    done: bool = False
    flight_id: str | None = None


def estimate_min(distance: float) -> int:
    """Return a rough airliner flight time, rounded to 5 minutes."""
    return 5 * round((distance / CRUISE_KT * 60 + EXTRA_MIN) / 5)


def make_duty(origin: Airport, destination: Airport, date: dt.date, **details: str) -> Duty:
    """Create an entry for a flight between two airports."""
    distance = distance_nm(origin.lat, origin.lon, destination.lat, destination.lon)
    return Duty(
        id=uuid.uuid4().hex,
        date=date,
        origin=origin.icao,
        destination=destination.icao,
        distance_nm=round(distance),
        minutes=estimate_min(distance),
        **details,
    )


class Roster:
    """All entries. Used on the event loop only."""

    def __init__(
        self,
        duties: Iterable[Duty] = (),
        save: Callable[[Duty], None] = lambda _: None,
        delete: Callable[[str], None] = lambda _: None,
    ) -> None:
        """Create the roster.

        Args:
            duties: Saved entries.
            save: Stores a new or changed entry.
            delete: Removes an entry by id.
        """
        self._duties = {duty.id: duty for duty in duties}
        self._save = save
        self._delete = delete

    def __len__(self) -> int:
        return len(self._duties)

    def reload(self, duties: Iterable[Duty]) -> None:
        """Use other entries, which are saved already."""
        self._duties = {duty.id: duty for duty in duties}

    def sorted(self) -> list[Duty]:
        """Return all entries by date, in the order they were added within a day."""
        return sorted(self._duties.values(), key=lambda duty: duty.date)

    def add(self, duties: Iterable[Duty]) -> None:
        """Add entries."""
        for duty in duties:
            self._put(duty)

    def _put(self, duty: Duty) -> None:
        self._duties[duty.id] = duty
        self._save(duty)

    def remove(self, duty_id: str) -> Duty:
        """Remove and return an entry. Raises KeyError if it does not exist."""
        duty = self._duties.pop(duty_id)
        self._delete(duty_id)
        return duty

    def mark(self, duty_id: str, done: bool) -> None:
        """Mark an entry as flown or not. Raises KeyError if it does not exist."""
        duty = self._duties[duty_id]
        flight_id = duty.flight_id if done else None
        self._put(duty.model_copy(update={"done": done, "flight_id": flight_id}))

    def next(self) -> Duty | None:
        """Return the first entry that is still to be flown."""
        return next((duty for duty in self.sorted() if not duty.done), None)

    def of_flight(self, flight_id: str) -> Duty | None:
        """Return the entry that a flight in the logbook fulfilled."""
        return next((d for d in self._duties.values() if d.flight_id == flight_id), None)

    def find(
        self,
        origin: str | None,
        destination: str | None,
        airline: str | None,
        callsign: str | None,
        airlines: Collection[str],
    ) -> Duty | None:
        """Return the open entry that a flight between two airports belongs to.

        Only entries within a week count, so that a free flight does not use up
        one planned for next month. A flight for one virtual airline never
        fulfils an entry of another.
        """
        today = dt.date.today()

        def fits(duty: Duty) -> bool:
            other = airline in airlines and duty.virtual_airline != airline
            return (
                not duty.done
                and (duty.origin, duty.destination) == (origin, destination)
                and abs(duty.date - today).days <= MATCH_DAYS
                and not other
            )

        return min(
            filter(fits, self.sorted()),
            key=lambda d: (not d.callsign or d.callsign != callsign, abs(d.date - today)),
            default=None,
        )

    def flown(self, flight: Flown, airlines: Collection[str]) -> None:
        """Mark the matching entry as done after a landing."""
        duty = self.of_flight(flight.id)
        if duty:
            if (duty.origin, duty.destination) == (flight.departure, flight.arrival):
                return
            self.mark(duty.id, False)  # It was only a stop on the way elsewhere.
        duty = self.find(
            flight.departure, flight.arrival, flight.airline, flight.callsign, airlines
        )
        if duty:
            self._put(duty.model_copy(update={"done": True, "flight_id": flight.id}))


# --- Roster maker ---------------------------------------------------------------


def _country(icao: str) -> str:
    if icao[:2] in INDIA:
        return "India"
    return icao[0] if icao[0] in ONE_LETTER_COUNTRIES else icao[:2]


def destinations(
    airports: Airports, airline: str, base: Airport, international: bool
) -> list[Airport]:
    """Return the airports a roster can include."""
    if network := NETWORKS.get(airline):
        codes = network["domestic"] + (network["international"] if international else "")
        return [a for a in map(airports.find, codes.split()) if a]
    return [
        a
        for a in airports.large()
        if international or _country(a.icao) == _country(base.icao)
    ]  # fmt: skip


def plan_legs(
    choices: Sequence[Airport], base: Airport, count: int, max_minutes: int, rng: random.Random
) -> list[tuple[Airport, Airport]]:
    """Return a chain of flights that starts at the base and ends there.

    Every airport is within range of the base, so there is always a way home. A
    single flight goes out only. Airports are repeated only when all others in
    range were used.

    Raises:
        ValueError: If no airport is in range.
    """

    def in_range(a: Airport, b: Airport) -> bool:
        distance = distance_nm(a.lat, a.lon, b.lat, b.lon)
        return distance >= SHORTEST_NM and estimate_min(distance) <= max_minutes

    around = [a for a in choices if a.icao != base.icao and in_range(base, a)]
    if not around:
        raise ValueError(f"No destinations within that flight time from {base.icao}")
    legs: list[tuple[Airport, Airport]] = []
    visits = dict.fromkeys((a.icao for a in around), 0)
    here = base
    for left in range(count, 0, -1):
        if left == 1 and here is not base:
            there = base
        else:
            options = [a for a in around if a is not here and in_range(here, a)]
            if options:
                fewest = min(visits[a.icao] for a in options)
                there = rng.choice([a for a in options if visits[a.icao] == fewest])
                visits[there.icao] += 1
            else:
                there = base
        legs.append((here, there))
        here = there
    return legs


def operation(
    airline: str | None, duty: Duty | None, chosen: str | None, airlines: dict[str, str]
) -> str:
    """Return the virtual airline code a flight counts for, or "" for a personal one.

    What the user chose beats the roster, and the roster beats the flight plan.
    """
    if chosen is not None:
        return chosen
    if duty:
        return duty.virtual_airline
    return airline if airline and airline in airlines else ""


def operation_name(code: str, airlines: dict[str, str]) -> str:
    """Return the display name of a virtual airline."""
    return airlines.get(code, code) if code else PERSONAL


def to_dict(duty: Duty, airports: Airports, airlines: dict[str, str]) -> dict[str, Any]:
    """Return an entry with names for display."""

    def city(icao: str) -> str:
        airport = airports.find(icao)
        return airport.city or airport.name if airport else ""

    return {
        **duty.model_dump(mode="json"),
        "virtual_airline_name": operation_name(duty.virtual_airline, airlines),
        "origin_city": city(duty.origin),
        "destination_city": city(duty.destination),
    }
