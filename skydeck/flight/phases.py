"""Detects the phase of flight from telemetry."""

from __future__ import annotations

from enum import StrEnum

from skydeck.sim.telemetry import Telemetry


class Phase(StrEnum):
    """Phases of flight."""

    PARKED = "parked"
    TAXI = "taxi"
    TAKEOFF = "takeoff"
    CLIMB = "climb"
    CRUISE = "cruise"
    DESCENT = "descent"
    APPROACH = "approach"
    LANDED = "landed"


GROUND_PHASES = frozenset({Phase.PARKED, Phase.TAXI, Phase.LANDED})

VS_SMOOTHING_S = 6.0
TAKEOFF_ROLL_KT = 40.0
VACATED_KT = 30.0
BOUNCE_HEIGHT_FT = 50.0
CLIMB_HEIGHT_FT = 1_000.0
APPROACH_HEIGHT_FT = 2_500.0


class PhaseDetector:
    """State machine. docs/ARCHITECTURE.md shows its transitions.

    Most transitions need their condition to hold for a few seconds, so that
    turbulence or a short level-off does not change the phase.
    """

    def __init__(self) -> None:
        self.phase: Phase | None = None
        self._vs = 0.0
        self._candidate: Phase | None = None
        self._held = 0.0

    def update(self, t: Telemetry, height_ft: float, dt: float) -> Phase | None:
        """Process a sample.

        Args:
            t: Telemetry.
            height_ft: Height of the wheels above the ground.
            dt: Simulator seconds since the previous sample.

        Returns:
            The current phase, or None until there is enough data.
        """
        if t.on_ground is None or t.gs_kt is None or t.vs_fpm is None:
            return self.phase
        if self.phase is None:
            self._vs = t.vs_fpm
            self.phase = self._first(t)
            return self.phase
        self._vs += (t.vs_fpm - self._vs) * min(1.0, dt / VS_SMOOTHING_S)
        target, hold = self._on_ground(t) if t.on_ground else self._in_air(t, height_ft)
        if target is self.phase:
            self._candidate = None
        elif target is self._candidate:
            self._held += dt
        else:
            self._candidate, self._held = target, 0.0
        if self._candidate and self._held >= hold:
            self.phase, self._candidate = self._candidate, None
        return self.phase

    def _first(self, t: Telemetry) -> Phase:
        if t.on_ground:
            return Phase.PARKED if t.gs_kt < 1 else Phase.TAXI
        if t.vs_fpm > 300:
            return Phase.CLIMB
        return Phase.DESCENT if t.vs_fpm < -300 else Phase.CRUISE

    def _on_ground(self, t: Telemetry) -> tuple[Phase, float]:
        """Return the phase to move to and how long its condition must hold."""
        if self.phase in (Phase.PARKED, Phase.TAXI):
            if t.gs_kt > TAKEOFF_ROLL_KT:
                return Phase.TAKEOFF, 0.5
            if self.phase is Phase.PARKED:
                return (Phase.TAXI, 1) if t.gs_kt > 2 else (Phase.PARKED, 0)
            stopped = t.gs_kt < 1 and (t.parking_brake or t.engine_running is False)
            return (Phase.PARKED, 3) if stopped else (Phase.TAXI, 0)
        if self.phase is Phase.TAKEOFF:  # Below this speed, the takeoff was rejected.
            return (Phase.TAXI, 2) if t.gs_kt < VACATED_KT else (Phase.TAKEOFF, 0)
        if self.phase is Phase.LANDED:
            return (Phase.TAXI, 2) if t.gs_kt < VACATED_KT else (Phase.LANDED, 0)
        return Phase.LANDED, 0

    def _in_air(self, t: Telemetry, height: float) -> tuple[Phase, float]:
        if self.phase in GROUND_PHASES:
            # After landing, a bounce must not count as a new takeoff.
            bounced = self.phase is Phase.LANDED and height < BOUNCE_HEIGHT_FT
            return (Phase.LANDED, 0) if bounced else (Phase.TAKEOFF, 0)
        if self.phase is Phase.TAKEOFF:
            low = height < CLIMB_HEIGHT_FT and self._vs > 0
            return (Phase.TAKEOFF, 0) if low else (Phase.CLIMB, 2)

        flaps_set = not t.flaps_max or bool(t.flaps_index)
        configured = bool(t.gear_down) and flaps_set
        if self._vs < -100 and (
            (height < APPROACH_HEIGHT_FT and configured) or height < CLIMB_HEIGHT_FT
        ):
            return Phase.APPROACH, 3
        if self._vs > 300:
            return Phase.CLIMB, 5
        if self.phase is Phase.APPROACH and height < APPROACH_HEIGHT_FT + 1_000:
            return Phase.APPROACH, 0
        if self._vs < -300:
            return Phase.DESCENT, 8
        if abs(self._vs) < 200:
            return Phase.CRUISE, 30
        return self.phase, 0
