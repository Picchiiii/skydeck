"""Measures and scores landings."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

from skydeck.sim.telemetry import Telemetry

MIN_AIRBORNE_S = 10.0
SETTLED_S = 4.0
TOUCH_AND_GO_FT = 50.0
G_WINDOW_S = 1.5

# (sink rate in fpm, score); values in between are interpolated.
SCORE_CURVE = ((50, 100), (100, 90), (200, 75), (350, 55), (600, 30), (1000, 0))
LABELS = ((90, "Butter"), (75, "Smooth"), (55, "Acceptable"), (30, "Firm"), (0, "Hard"))


@dataclass(frozen=True, slots=True)
class Landing:
    """Result of one landing. Attitude and speeds are from just before contact."""

    fpm: int
    g_force: float
    pitch_deg: float | None
    bank_deg: float | None
    ias_kt: float | None
    gs_kt: float | None
    headwind_kt: float | None
    crosswind_kt: float | None
    bounces: int
    score: int
    label: str


def score_landing(fpm: float, g_force: float, bank_deg: float, bounces: int) -> tuple[int, str]:
    """Score a landing from 0 to 100.

    The sink rate sets the base score. Points are taken off for each bounce (8),
    for load above 1.5 g (20 per g) and for bank beyond 5 degrees (2 per degree).

    Args:
        fpm: Sink rate at touchdown, positive.
        g_force: Highest load factor.
        bank_deg: Bank angle at touchdown.
        bounces: Number of times the aircraft left the ground again.

    Returns:
        Score and label.
    """
    fpm = abs(fpm)
    if fpm <= SCORE_CURVE[0][0]:
        score = 100.0
    else:
        score = 0.0
        for (x1, y1), (x2, y2) in pairwise(SCORE_CURVE):
            if x1 < fpm <= x2:
                score = y1 + (y2 - y1) * (fpm - x1) / (x2 - x1)
    score -= 8 * bounces
    score -= 20 * max(0.0, g_force - 1.5)
    score -= 2 * max(0.0, abs(bank_deg) - 5)
    points = round(max(0.0, score))
    return points, next(label for limit, label in LABELS if points >= limit)


class LandingAnalyzer:
    """Watches for touchdown and reports once the aircraft has settled."""

    def __init__(self) -> None:
        self._airborne_s = 0.0
        self._last_air: Telemetry | None = None
        self._approach: Telemetry | None = None  # last sample before first contact
        self._old_velocity: float | None = None
        self._fpm = 0.0
        self._peak_g = 0.0
        self._contacts = 0
        self._ground_s = 0.0
        self._was_on_ground = True

    def update(self, t: Telemetry, height_ft: float, dt: float) -> Landing | None:
        """Process a sample and return a landing when one is complete."""
        if t.on_ground is None:
            return None
        contact = t.on_ground and not self._was_on_ground
        self._was_on_ground = t.on_ground

        if self._approach is None:
            if not t.on_ground:
                self._airborne_s += dt
                self._last_air = t
                self._old_velocity = t.touchdown_fpm
                return None
            started = contact and self._last_air and self._airborne_s >= MIN_AIRBORNE_S
            if not started:
                self._airborne_s = 0.0
                return None
            self._approach = self._last_air
            self._fpm = self._peak_g = 0.0
            self._contacts = 0

        if contact:
            self._contacts += 1
            self._ground_s = 0.0
            self._fpm = max(self._fpm, -(self._last_air.vs_fpm or 0.0))
        if t.on_ground:
            self._ground_s += dt
            if self._ground_s <= G_WINDOW_S:
                self._peak_g = max(self._peak_g, t.g_force or 0.0)
            return self._finish(t) if self._ground_s >= SETTLED_S else None
        self._last_air = t
        return self._finish(t) if height_ft > TOUCH_AND_GO_FT else None

    def _finish(self, t: Telemetry) -> Landing:
        before = self._approach
        # The sim's own measurement is exact, but some aircraft never update it.
        measured = t.touchdown_fpm
        exact = measured and measured != self._old_velocity and self._contacts == 1
        fpm = measured if exact else self._fpm
        bounces = self._contacts - 1
        score, label = score_landing(fpm, self._peak_g, before.bank_deg or 0.0, bounces)
        self._approach = None
        self._airborne_s = 0.0
        self._old_velocity = measured
        return Landing(
            fpm=round(fpm),
            g_force=round(self._peak_g, 2),
            pitch_deg=before.pitch_deg,
            bank_deg=before.bank_deg,
            ias_kt=before.ias_kt,
            gs_kt=before.gs_kt,
            headwind_kt=before.headwind_kt,
            crosswind_kt=before.crosswind_kt,
            bounces=bounces,
            score=score,
            label=label,
        )
