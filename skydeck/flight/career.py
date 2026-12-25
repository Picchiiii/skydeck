"""Rank, streaks and achievements, worked out from the logbook.

These are SkyDeck's own and have nothing to do with the ranks of any airline. Nothing
is stored: a change in the logbook, such as who a flight counts for, shows at once.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

RANKS = (
    (0, "Cadet"),
    (5, "Second officer"),
    (20, "First officer"),
    (60, "Senior first officer"),
    (120, "Captain"),
    (250, "Senior captain"),
    (500, "Fleet captain"),
)  # hours, title
GOOD_SCORE = 80
EQUATOR_NM = 21_600


@dataclass(frozen=True, slots=True)
class Achievement:
    """A goal. ``value`` names the figure of ``Progress`` that has to reach it."""

    id: str
    title: str
    text: str
    value: str
    goal: float
    unit: str = ""  # "h", "nm", "kt" or nothing for a plain count


ACHIEVEMENTS = (
    Achievement("first", "First flight", "Complete a flight", "flights", 1),
    Achievement("flights_10", "Regular", "Complete 10 flights", "flights", 10),
    Achievement("flights_50", "Frequent flyer", "Complete 50 flights", "flights", 50),
    Achievement("hours_25", "Settled in", "Spend 25 hours in the air", "hours", 25, "h"),
    Achievement("hours_100", "Hundred hours", "Spend 100 hours in the air", "hours", 100, "h"),
    Achievement("long_haul", "Long haul", "Stay in the air for 6 hours", "longest_h", 6, "h"),
    Achievement(
        "equator", "Around the world", "Fly the length of the equator", "nm", EQUATOR_NM, "nm"
    ),
    Achievement("airports_10", "Explorer", "Visit 10 airports", "airports", 10),
    Achievement("airports_50", "Globetrotter", "Visit 50 airports", "airports", 50),
    Achievement("fleet", "Mixed fleet", "Fly 5 aircraft or liveries", "aircraft", 5),
    Achievement("feather", "Feather touch", "Score 95 for a landing", "best_score", 95),
    Achievement(
        "steady", "Steady hands", "Score 80 or more on 10 landings in a row", "good_run", 10
    ),
    Achievement("stable", "By the book", "Fly 5 stable approaches in a row", "stable_run", 5),
    Achievement("crosswind", "Sideways", "Land with 15 kt of crosswind", "crosswind_kt", 15, "kt"),
    Achievement("week", "Every day", "Fly on 7 days in a row", "best_streak", 7),
    Achievement("duty", "On duty", "Complete 10 flights from your roster", "rostered", 10),
)


@dataclass
class Progress:
    """Figures after some flights. Runs keep their best value, so goals are never lost."""

    flights: int = 0
    hours: float = 0.0
    longest_h: float = 0.0
    nm: float = 0.0
    rostered: int = 0
    best_score: int = 0
    crosswind_kt: float = 0.0
    good_run: int = 0
    stable_run: int = 0
    streak: int = 0
    best_streak: int = 0
    last_day: date | None = None
    _good: int = 0
    _stable: int = 0
    _airports: set[str] = field(default_factory=set)
    _aircraft: set[str] = field(default_factory=set)

    @property
    def airports(self) -> int:
        """Number of different airports."""
        return len(self._airports)

    @property
    def aircraft(self) -> int:
        """Number of different aircraft titles."""
        return len(self._aircraft)

    def add(self, flight: dict[str, Any], landings: Iterable[dict[str, Any]], day: date) -> None:
        """Count one more flight, in the order they were flown."""
        self.flights += 1
        self.hours += flight["air_s"] / 3600
        self.longest_h = max(self.longest_h, flight["air_s"] / 3600)
        self.nm += flight["distance_nm"]
        self.rostered += flight["rostered"]
        self._airports |= {flight["departure"], flight["arrival"]} - {None}
        self._aircraft |= {flight["aircraft"]} - {None}
        if day != self.last_day:
            follows = self.last_day is not None and day - self.last_day == timedelta(days=1)
            self.streak = self.streak + 1 if follows else 1
            self.best_streak = max(self.best_streak, self.streak)
            self.last_day = day
        for landing in landings:
            if landing["airport"]:
                self._airports.add(landing["airport"])
            self.best_score = max(self.best_score, landing["score"])
            self.crosswind_kt = max(self.crosswind_kt, abs(landing["crosswind_kt"] or 0))
            self._good = self._good + 1 if landing["score"] >= GOOD_SCORE else 0
            self.good_run = max(self.good_run, self._good)
            if (stable := landing["approach_stable_ft"]) is not None:
                self._stable = self._stable + 1 if stable else 0
                self.stable_run = max(self.stable_run, self._stable)


def flying_day(started_at: str) -> date:
    """Return the date on the pilot's own calendar, not in UTC."""
    return datetime.fromisoformat(started_at).astimezone().date()


def career(
    flights: Sequence[dict[str, Any]], landings: Iterable[dict[str, Any]], today: date
) -> dict[str, Any]:
    """Work out a career.

    Args:
        flights: Flights as in the logbook, in any order. Only complete ones count.
        landings: Landings as in the logbook, in any order.
        today: Date for the current streak.
    """
    by_flight: dict[str, list[dict[str, Any]]] = {}
    for landing in sorted(landings, key=lambda entry: entry["id"]):
        by_flight.setdefault(landing["flight_id"], []).append(landing)
    now, earned = Progress(), {}
    for flight in sorted(flights, key=lambda entry: entry["started_at"]):
        if not flight["complete"]:
            continue
        day = flying_day(flight["started_at"])
        now.add(flight, by_flight.get(flight["id"], ()), day)
        for goal in ACHIEVEMENTS:
            if goal.id not in earned and getattr(now, goal.value) >= goal.goal:
                earned[goal.id] = day
    level = max(i for i, (hours, _) in enumerate(RANKS) if now.hours >= hours)
    following = RANKS[level + 1] if level + 1 < len(RANKS) else None
    # Not having flown yet today does not end a streak.
    running = now.last_day is not None and today - now.last_day <= timedelta(days=1)
    return {
        "flights": now.flights,
        "hours": round(now.hours, 2),
        "rank": RANKS[level][1],
        "rank_from_h": RANKS[level][0],
        "next_rank": {"title": following[1], "hours": following[0]} if following else None,
        "streak_days": now.streak if running else 0,
        "best_streak_days": now.best_streak,
        "achievements": [
            {
                "id": goal.id,
                "title": goal.title,
                "text": goal.text,
                "value": round(min(getattr(now, goal.value), goal.goal), 1),
                "goal": goal.goal,
                "unit": goal.unit,
                "earned_on": earned[goal.id].isoformat() if goal.id in earned else None,
            }
            for goal in ACHIEVEMENTS
        ],
    }


def careers(
    flights: Sequence[dict[str, Any]], landings: Sequence[dict[str, Any]], today: date
) -> list[dict[str, Any]]:
    """Return the career over all flights, then one for each airline and personal flights."""
    result = [{"operation": None, "name": "All flights", **career(flights, landings, today)}]
    names = {flight["operation"]: flight["operation_name"] for flight in flights}
    for code, name in sorted(names.items(), key=lambda entry: entry[1]):
        own = [flight for flight in flights if flight["operation"] == code]
        result.append({"operation": code, "name": name, **career(own, landings, today)})
    return result
