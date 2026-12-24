"""Progress along a planned route."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from skydeck.flight.geo import distance_nm

LOOK_AHEAD = 6
ON_ROUTE_NM = 10.0
OFF_ROUTE_NM = 40.0


@dataclass(frozen=True, slots=True)
class Waypoint:
    """A point on the route."""

    ident: str
    lat: float
    lon: float
    altitude_ft: int | None = None
    airway: str = ""


@dataclass(frozen=True, slots=True)
class Progress:
    """Where the aircraft is on the route."""

    remaining_nm: float
    next: Waypoint
    next_nm: float


class RouteTracker:
    """Finds the current leg and the distance left along the route.

    A leg fits when flying from its start to its end by way of the aircraft is
    hardly a detour. Later legs are preferred to earlier ones, so routes that
    cross themselves do not confuse it.
    """

    def __init__(self, points: Sequence[Waypoint]) -> None:
        self._points = points
        self._lengths = [distance_nm(a.lat, a.lon, b.lat, b.lon) for a, b in pairwise(points)]
        self._after = [0.0] * len(points)  # distance from each point to the end
        for i in range(len(points) - 2, -1, -1):
            self._after[i] = self._after[i + 1] + self._lengths[i]
        self._leg: int | None = None

    @property
    def total_nm(self) -> float:
        """Length of the whole route."""
        return self._after[0]

    def _detour(self, leg: int, lat: float, lon: float) -> float:
        a, b = self._points[leg], self._points[leg + 1]
        return (
            distance_nm(a.lat, a.lon, lat, lon)
            + distance_nm(lat, lon, b.lat, b.lon)
            - self._lengths[leg]
        )

    def locate(self, lat: float, lon: float) -> Progress | None:
        """Return the progress, or None when far away from the route."""
        count = len(self._lengths)
        if not count:
            return None
        start = self._leg or 0
        nearby = range(start, min(count, start + LOOK_AHEAD))
        best = min(nearby, key=lambda i: self._detour(i, lat, lon))
        if self._leg is None or self._detour(best, lat, lon) > ON_ROUTE_NM:
            # Just started, or a shortcut skipped several points.
            best = min(range(start, count), key=lambda i: self._detour(i, lat, lon))
        if self._detour(best, lat, lon) > OFF_ROUTE_NM:
            return None
        self._leg = best
        point = self._points[best + 1]
        to_next = distance_nm(lat, lon, point.lat, point.lon)
        return Progress(to_next + self._after[best + 1], point, to_next)
