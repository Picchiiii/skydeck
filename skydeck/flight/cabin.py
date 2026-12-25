"""Announcements to the passengers, timed by the flight.

The texts are our own, not those of a real airline.
"""

from __future__ import annotations

from dataclasses import dataclass

from skydeck.flight.alerts import Alert
from skydeck.flight.phases import Phase

WELCOME_AFTER_S = 45.0
GOODBYE_AFTER_S = 10.0
BELTS_FT = 10_000.0


@dataclass(frozen=True, slots=True)
class Passage:
    """What the announcements need to know about the flight."""

    phase: Phase
    airline: str  # name of the virtual airline; empty for a personal flight
    callsign: str
    destination: str  # city
    altitude_ft: float
    ete_min: float | None
    local_time_s: int | None
    flown: bool


def greeting(local_time_s: int | None) -> str:
    """Return the greeting for the time of day in the simulator."""
    if local_time_s is None:
        return "Hello"
    hour = local_time_s / 3600
    if 4 <= hour < 12:
        return "Good morning"
    return "Good afternoon" if 12 <= hour < 17 else "Good evening"


def _flight(p: Passage) -> str:
    number = p.callsign.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    flight = f"flight {' '.join(number)}" if number.isalnum() and number else "this flight"
    return f"{p.airline} {flight}" if p.airline else flight


def _duration(minutes: float) -> str:
    whole = max(5, round(minutes / 5) * 5)
    hours, rest = divmod(whole, 60)
    parts = [f"{hours} hour{'s' if hours > 1 else ''}"] if hours else []
    return " and ".join(parts + ([f"{rest} minutes"] if rest else []))


class Cabin:
    """Decides which announcement is due. Each one comes once per flight."""

    def __init__(self) -> None:
        self.airline = ""  # of the flight so far; its plan is gone when it says goodbye
        self._made: set[str] = set()
        self._phase: Phase | None = None
        self._since = 0.0

    def update(self, p: Passage, dt: float) -> Alert | None:
        """Process a sample and return the announcement to make now."""
        self._since = self._since + dt if p.phase is self._phase else 0.0
        self._phase = p.phase
        found = self._due(p)
        if not found or found[0] in self._made:
            return None
        self._made.add(found[0])
        return Alert("cabin", "info", f"Cabin: {found[1]}", found[2])

    def _due(self, p: Passage) -> tuple[str, str, str] | None:
        to = p.destination
        match p.phase:
            case Phase.PARKED if p.flown and self._since >= GOODBYE_AFTER_S:
                by = f"flying with {p.airline}" if p.airline else "flying with us"
                return "goodbye", "Goodbye", f"Thank you for {by}. We hope to see you again soon."
            case Phase.PARKED if not p.flown and to and self._since >= WELCOME_AFTER_S:
                return (
                    "welcome",
                    "Welcome aboard",
                    f"{greeting(p.local_time_s)}, ladies and gentlemen. Welcome aboard"
                    f" {_flight(p)} to {to}. Please stow your bags, take your seat"
                    " and fasten your seat belt.",
                )
            case Phase.TAXI if not p.flown:
                return (
                    "safety",
                    "Safety on board",
                    "Ladies and gentlemen, please fasten your seat belts, put your seat backs"
                    " upright and fold your tables. The emergency exits are marked by signs."
                    " Cabin crew, prepare for takeoff.",
                )
            case Phase.TAXI:
                place = f"Welcome to {to}. " if to else ""
                return (
                    "arrived", "Welcome to the destination",
                    f"Ladies and gentlemen, {place}Please stay seated with your seat belt"
                    " fastened until the seat belt sign is off.",
                )  # fmt: skip
            case Phase.CLIMB if p.altitude_ft > BELTS_FT:
                return (
                    "climb",
                    "After takeoff",
                    "Ladies and gentlemen, you may now use your electronic devices. Please keep"
                    " your seat belt fastened while you are seated.",
                )
            case Phase.CRUISE:
                level = f"We are cruising at {round(p.altitude_ft, -3):,.0f} feet"
                left = (
                    f" and expect to arrive in {to} in about {_duration(p.ete_min)}"
                    if to and p.ete_min is not None else ""
                )  # fmt: skip
                return (
                    "cruise", "From the flight deck",
                    f"Ladies and gentlemen, this is the flight deck. {level}{left}. Sit back and"
                    " enjoy the flight.",
                )  # fmt: skip
            case Phase.DESCENT if p.altitude_ft > BELTS_FT:
                where = f"our descent to {to}" if to else "our descent"
                return (
                    "descent",
                    "Descent",
                    f"Ladies and gentlemen, we have started {where}. Please return to your seats,"
                    " fasten your seat belts and fold your tables.",
                )
            case Phase.APPROACH:
                return "landing", "Seats for landing", "Cabin crew, seats for landing."
        return None
