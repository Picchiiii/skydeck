"""Distances and the airport database."""

from __future__ import annotations

import csv
import math
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from skydeck.sim.simvars import DATA_DIR

EARTH_RADIUS_NM = 3440.065


def distance_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance in nautical miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    half_lat = math.sin((p2 - p1) / 2)
    half_lon = math.sin(math.radians(lon2 - lon1) / 2)
    a = half_lat**2 + math.cos(p1) * math.cos(p2) * half_lon**2
    return 2 * EARTH_RADIUS_NM * math.asin(min(1.0, math.sqrt(a)))


def plain(text: str) -> str:
    """Return lower-case text without accents, so "zurich" finds "Zürich"."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


@dataclass(frozen=True, slots=True)
class Airport:
    """One airport. ``size`` is L, M or S."""

    icao: str
    name: str
    city: str
    lat: float
    lon: float
    elevation_ft: float
    size: str


class Airports:
    """Airport lookup by code, name and position."""

    def __init__(self, path: Path = DATA_DIR / "airports.csv") -> None:
        with path.open(encoding="utf-8", newline="") as file:
            self._by_code = {
                row["icao"]: Airport(
                    row["icao"],
                    row["name"],
                    row["city"],
                    float(row["lat"]),
                    float(row["lon"]),
                    float(row["elevation_ft"]),
                    row["size"],
                )
                for row in csv.DictReader(file)
            }
        self._names = [(plain(a.city), plain(a.name), a) for a in self._by_code.values()]

    def find(self, code: str) -> Airport | None:
        """Return the airport with this ICAO code."""
        return self._by_code.get(code.strip().upper())

    def large(self) -> list[Airport]:
        """Return all large airports."""
        return [a for a in self._by_code.values() if a.size == "L"]

    def nearest(self, lat: float, lon: float, within_nm: float = 5.0) -> Airport | None:
        """Return the closest airport within a distance, or None."""
        band = within_nm / 60
        best = min(
            (
                (distance_nm(lat, lon, a.lat, a.lon), a.icao)
                for a in self._by_code.values()
                if abs(a.lat - lat) <= band
            ),
            default=None,
        )
        return self._by_code[best[1]] if best and best[0] <= within_nm else None

    def search(self, text: str, limit: int = 8) -> list[Airport]:
        """Find airports by code, city or name.

        Matching codes come first, then larger airports before smaller ones,
        because "lyon" rarely means the airfield of Lyons, Kansas.
        """
        needle = plain(text.strip())
        if len(needle) < 2:
            return []
        found = []
        for city, name, a in self._names:
            by_code = a.icao.lower().startswith(needle)
            if city.startswith(needle):
                rank = 0
            elif name.startswith(needle) or f" {needle}" in city:
                rank = 1
            elif by_code or needle in name:
                rank = 2
            else:
                continue
            found.append((not by_code, "LMS".index(a.size), rank, a.icao, a))
        return [entry[-1] for entry in sorted(found, key=lambda entry: entry[:-1])[:limit]]
