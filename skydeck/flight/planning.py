"""Descent and fuel calculations."""

from __future__ import annotations

from collections import deque

NM_PER_1000_FT = 3.0
MIN_SPEED_KT = 30.0


def descent_distance_nm(altitude_ft: float, target_ft: float) -> float:
    """Return the distance a descent needs by the 3:1 rule: 3 NM per 1,000 ft."""
    return max(0.0, altitude_ft - target_ft) / 1000 * NM_PER_1000_FT


def minutes_to_descent(
    altitude_ft: float, target_ft: float, distance_nm: float, gs_kt: float
) -> float | None:
    """Return minutes until the top of descent.

    Negative once it has been passed, None when too slow to tell.
    """
    if gs_kt < MIN_SPEED_KT:
        return None
    return (distance_nm - descent_distance_nm(altitude_ft, target_ft)) / gs_kt * 60


def path_deviation_ft(altitude_ft: float, target_ft: float, distance_nm: float) -> float:
    """Return the height above (positive) or below the 3:1 descent path."""
    return altitude_ft - (target_ft + distance_nm / NM_PER_1000_FT * 1000)


def required_vs_fpm(
    altitude_ft: float, target_ft: float, distance_nm: float, gs_kt: float
) -> float | None:
    """Return the steady vertical speed that reaches the target altitude on time."""
    if gs_kt < MIN_SPEED_KT or distance_nm < 0.5:
        return None
    return -(altitude_ft - target_ft) / (distance_nm / gs_kt * 60)


class BurnMeter:
    """Fuel burn in kg per hour, measured from the change in fuel weight.

    This works for every aircraft, whatever its number and type of engines.
    """

    WINDOW_S = 120.0
    MIN_SPAN_S = 30.0

    def __init__(self) -> None:
        self._samples: deque[tuple[float, float]] = deque()
        self._time = 0.0
        self.used_kg = 0.0

    def update(self, fuel_kg: float | None, dt: float) -> None:
        """Add a fuel reading taken ``dt`` seconds after the previous one."""
        self._time += dt
        if fuel_kg is None:
            return
        if self._samples:
            change = self._samples[-1][1] - fuel_kg
            if change < 0 or change > max(50.0, 0.05 * fuel_kg):
                self._samples.clear()  # Refuelled, or fuel was edited.
            else:
                self.used_kg += change
        self._samples.append((self._time, fuel_kg))
        while self._time - self._samples[0][0] > self.WINDOW_S:
            self._samples.popleft()

    @property
    def kg_per_hour(self) -> float | None:
        """Current burn rate, or None until there is enough data."""
        if not self._samples:
            return None
        (t1, f1), (t2, f2) = self._samples[0], self._samples[-1]
        return (f1 - f2) / (t2 - t1) * 3600 if t2 - t1 >= self.MIN_SPAN_S else None
