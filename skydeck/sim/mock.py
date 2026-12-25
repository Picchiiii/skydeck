"""A simulated A320neo flight from Zurich to Geneva, for use without MSFS.

It is a simple point-mass model: believable numbers, not real aerodynamics. The
values use the same keys, units and signs as SimConnect. Airport positions are
approximate.
"""

from __future__ import annotations

import logging
import math
import time
from bisect import bisect_right
from enum import StrEnum
from itertools import pairwise

from skydeck.sim.source import RatePolicy, SampleCallback, SimSource, SimStatus, StatusCallback
from skydeck.sim.telemetry import LB_TO_KG

log = logging.getLogger(__name__)

Point = tuple[float, float]

STEP_S = 0.05
RESTART_S = 60.0
DROP_S = 10.0

CRUISE_FT = 18_000.0
FUEL_CAPACITY_GAL = 6_267.0
FUEL_KG_PER_GAL = 3.04
MAGNETIC_VARIATION = 3.0
GLIDE_FT_PER_NM = 1000 / 3  # the 3:1 rule
ROTATE_KT = 140.0

DEP_ELEVATION_FT = 1_416.0
ARR_ELEVATION_FT = 1_411.0
DEP_STAND: Point = (47.4535, 8.5565)
DEP_TAXIWAY: Point = (47.4552, 8.5690)
DEP_THRESHOLD: Point = (47.45697, 8.57030)  # LSZH runway 28
DEP_RUNWAY_END: Point = (47.45893, 8.53690)
EN_ROUTE: Point = (46.95, 7.45)
ARR_THRESHOLD: Point = (46.24880, 6.12780)  # LSGG runway 22
ARR_RUNWAY_END: Point = (46.22780, 6.09180)
ARR_STAND: Point = (46.2330, 6.1090)


class Stage(StrEnum):
    """Steps of the mock flight."""

    PARKED = "parked"
    TAXI_OUT = "taxi_out"
    TAKEOFF = "takeoff"
    AIRBORNE = "airborne"
    ROLLOUT = "rollout"
    TAXI_IN = "taxi_in"
    SHUTDOWN = "shutdown"


def _distance_nm(a: Point, b: Point) -> float:
    """Flat-earth distance, accurate enough for this short route."""
    north = (b[0] - a[0]) * 60
    east = (b[1] - a[1]) * 60 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(north, east)


def _bearing(a: Point, b: Point) -> float:
    north = b[0] - a[0]
    east = (b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.degrees(math.atan2(east, north)) % 360


def _between(a: Point, b: Point, fraction: float) -> Point:
    return a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction


def _extend(a: Point, b: Point, distance_nm: float) -> Point:
    """Return the point ``distance_nm`` past ``b`` on the line from ``a``."""
    return _between(a, b, 1 + distance_nm / _distance_nm(a, b))


def _smooth(points: list[Point], rounds: int = 5) -> list[Point]:
    """Round the corners of a line (Chaikin's algorithm), keeping its ends."""
    for _ in range(rounds):
        cut = [points[0]]
        for a, b in pairwise(points):
            cut += [_between(a, b, 0.25), _between(a, b, 0.75)]
        points = [*cut, points[-1]]
    return points


def _approach(value: float, target: float, max_change: float) -> float:
    """Move ``value`` towards ``target`` by at most ``max_change``."""
    return value + max(-max_change, min(max_change, target - value))


class MockFlight:
    """State of one mock flight, advanced in fixed time steps."""

    def __init__(self) -> None:
        exit_point = _between(ARR_THRESHOLD, ARR_RUNWAY_END, 0.85)
        airborne = _smooth(
            [
                DEP_RUNWAY_END,
                _extend(DEP_THRESHOLD, DEP_RUNWAY_END, 6),
                EN_ROUTE,
                _extend(ARR_RUNWAY_END, ARR_THRESHOLD, 12),
                ARR_THRESHOLD,
            ]
        )
        self._path = [
            DEP_STAND,
            DEP_TAXIWAY,
            DEP_THRESHOLD,
            *airborne,
            exit_point,
            ARR_STAND,
        ]
        self._along = [0.0]
        for a, b in pairwise(self._path):
            self._along.append(self._along[-1] + _distance_nm(a, b))
        self._s_lineup = self._along[2]
        self._s_threshold = self._along[-3]
        self._s_touchdown = self._s_threshold + 0.2
        self._s_exit = self._along[-2]
        self._s_end = self._along[-1]

        self.stage = Stage.PARKED
        self.elapsed = 0.0
        self._stage_since = 0.0
        self._s = 0.0
        self._ias = 0.0
        self._altitude = DEP_ELEVATION_FT
        self._vs = 0.0
        self._pitch = 0.0
        self._bank = 0.0
        self._heading = _bearing(DEP_STAND, DEP_TAXIWAY)
        self._g = 1.0
        self._touchdown_g = 0.0
        self._touchdown_fps = 0.0
        self.rate = 1.0
        self._fuel_kg = 6_200.0
        self._gear = 1.0
        # Raw values set by remote control, until the next stage of the flight.
        self._set: dict[str, float] = {}
        self._radios = {
            "com1_active": 118.1,
            "com1_standby": 121.5,
            "nav1_active": 110.9,
            "nav1_standby": 115.75,
            "transponder": float(0x1000),
        }

    # --- Derived values -------------------------------------------------------

    @property
    def on_ground(self) -> bool:
        """Whether the wheels are on the ground."""
        return self.stage is not Stage.AIRBORNE

    @property
    def distance_to_go(self) -> float:
        """Track distance to the touchdown point in nautical miles."""
        return self._s_touchdown - self._s

    @property
    def descending(self) -> bool:
        """Whether the aircraft has passed the top of descent."""
        return self._glide_altitude() <= CRUISE_FT

    def _ground_elevation(self) -> float:
        fraction = min(1.0, max(0.0, self._s / self._s_threshold))
        return DEP_ELEVATION_FT + (ARR_ELEVATION_FT - DEP_ELEVATION_FT) * fraction

    def _agl(self) -> float:
        return self._altitude - self._ground_elevation()

    def _glide_altitude(self) -> float:
        return ARR_ELEVATION_FT + self.distance_to_go * GLIDE_FT_PER_NM

    def _wind(self) -> tuple[float, float]:
        height = min(1.0, self._agl() / 18_000)
        gust = 1.5 * math.sin(self.elapsed / 7) * (1 if self._agl() < 5_000 else 0.3)
        return 250 + 20 * height, 11 + 34 * height + gust

    def _tas(self) -> float:
        return self._ias * (1 + self._altitude / 1000 * 0.0165)

    def _ground_speed(self) -> float:
        if self.on_ground:
            return self._ias
        direction, speed = self._wind()
        return max(0.0, self._tas() - speed * math.cos(math.radians(direction - self._heading)))

    def _position(self) -> Point:
        i = min(bisect_right(self._along, self._s), len(self._along) - 1)
        length = self._along[i] - self._along[i - 1]
        return _between(
            self._path[i - 1],
            self._path[i],
            (self._s - self._along[i - 1]) / length if length else 0.0,
        )

    def _path_bearing(self) -> float:
        i = min(bisect_right(self._along, self._s), len(self._along) - 1)
        return _bearing(self._path[i - 1], self._path[i])

    # --- Simulation -----------------------------------------------------------

    def _enter(self, stage: Stage) -> None:
        self.stage = stage
        self._set.clear()
        self._stage_since = self.elapsed

    @property
    def stage_time(self) -> float:
        """Seconds since the current stage began."""
        return self.elapsed - self._stage_since

    def step(self, dt: float) -> None:
        """Advance the flight by ``dt`` seconds."""
        self.elapsed += dt
        previous_vs = self._vs
        match self.stage:
            case Stage.PARKED:
                if self.stage_time > 20:
                    self._enter(Stage.TAXI_OUT)
            case Stage.TAXI_OUT:
                self._taxi(self._s_lineup, dt)
                if self._s_lineup - self._s < 0.0005:
                    self._s = self._s_lineup
                    self._ias = 0
                    self._enter(Stage.TAKEOFF)
            case Stage.TAKEOFF:
                self._takeoff(dt)
            case Stage.AIRBORNE:
                self._fly(dt)
            case Stage.ROLLOUT:
                self._ias = _approach(self._ias, 25, 4 * dt)
                self._pitch = _approach(self._pitch, 0, 2 * dt)
                if self._s >= self._s_exit:
                    self._enter(Stage.TAXI_IN)
            case Stage.TAXI_IN:
                self._taxi(self._s_end, dt)
                if self._s_end - self._s < 0.0005:
                    self._ias = 0
                    self._enter(Stage.SHUTDOWN)
            case Stage.SHUTDOWN:
                pass

        self._s = min(self._s_end, self._s + self._ground_speed() * dt / 3600)
        self._turn(dt)
        self._touchdown_g = max(0.0, self._touchdown_g - 1.5 * dt)
        manoeuvre = (self._vs - previous_vs) / dt / 60 / 32.17 if not self.on_ground else 0.0
        load = 1 / math.cos(math.radians(self._bank)) + manoeuvre
        self._g = _approach(self._g, load, 1.5 * dt)
        self._gear = _approach(self._gear, 1.0 if self._gear_down() else 0.0, dt / 8)
        self._fuel_kg = max(0.0, self._fuel_kg - self._fuel_flow() * dt / 3600)
        if self.on_ground:
            self._altitude = self._ground_elevation()

    def _taxi(self, stop_at: float, dt: float) -> None:
        # Slows down in proportion to the distance left, but never quite stalls.
        target = min(15.0, 1.5 + (stop_at - self._s) * 400)
        self._ias = _approach(self._ias, target, 2 * dt)

    def _takeoff(self, dt: float) -> None:
        if self.stage_time < 8:
            return
        self._ias = _approach(self._ias, 170, 4 * dt)
        if self._ias >= ROTATE_KT:
            self._pitch = _approach(self._pitch, 12, 2.5 * dt)
        if self._pitch >= 8:
            self._enter(Stage.AIRBORNE)

    def _fly(self, dt: float) -> None:
        agl = self._agl()
        self._ias = _approach(self._ias, self._target_speed(agl), 1.6 * dt)
        glide = self._glide_altitude()
        if self.descending:
            if agl < 35:
                self._vs = _approach(self._vs, -160, 250 * dt)
            else:
                target = -self._ground_speed() * GLIDE_FT_PER_NM / 60 + (glide - self._altitude) * 6
                self._vs = _approach(self._vs, max(-3000.0, target), 150 * dt)
        else:
            climb = 2_400 if self._altitude < 10_000 else 1_800
            self._vs = _approach(self._vs, min(climb, (CRUISE_FT - self._altitude) * 3), 250 * dt)
        self._altitude += self._vs * dt / 60

        path_angle = math.degrees(math.atan2(self._vs / 60, max(60, self._ground_speed()) * 1.688))
        angle_of_attack = max(2.0, min(6.0, 8 - (self._ias - 130) * 0.05))
        self._pitch = _approach(self._pitch, path_angle + angle_of_attack, 2.5 * dt)

        if self.descending and self._agl() <= 0:
            self._touchdown_g = abs(self._vs) / 700
            self._touchdown_fps = abs(self._vs) / 60
            self._vs = 0.0
            self._enter(Stage.ROLLOUT)

    def _target_speed(self, agl: float) -> float:
        if self.descending:
            for distance, speed in ((5, 138), (8, 160), (12, 180), (20, 210)):
                if self.distance_to_go < distance:
                    return speed
        if agl < 1_500:
            return 165
        return 245 if self._altitude < 10_800 else 290

    def _turn(self, dt: float) -> None:
        error = (self._path_bearing() - self._heading + 180) % 360 - 180
        change = _approach(0, error, (12 if self.on_ground else 3) * dt)
        self._heading = (self._heading + change) % 360
        speed = self._ground_speed() * 0.5144
        turn = 0.0 if self.on_ground else math.radians(error / 4)
        bank = math.degrees(math.atan(speed * max(-0.05, min(0.05, turn)) / 9.81))
        self._bank = _approach(self._bank, max(-25.0, min(25.0, bank)), 4 * dt)

    def _engines_running(self) -> bool:
        if self.stage is Stage.PARKED:
            return self.stage_time > 8
        return not (self.stage is Stage.SHUTDOWN and self.stage_time > 5)

    def _fuel_flow(self) -> float:
        if not self._engines_running():
            return 0.0
        if self.on_ground:
            return 5_000.0 if self.stage is Stage.TAKEOFF else 600.0
        if self._vs > 300:
            return 4_800.0
        return 900.0 if self._vs < -300 else 2_400.0

    def _gear_down(self) -> bool:
        if "gear_handle" in self._set:
            return self._set["gear_handle"] > 0.5
        if self.on_ground:
            return True
        return self.distance_to_go < 6.5 if self.descending else self._agl() < 100

    def _flaps(self) -> int:
        if self.stage in (Stage.TAXI_OUT, Stage.TAKEOFF):
            return 1
        if self.stage is Stage.ROLLOUT:
            return 4
        if self.stage is not Stage.AIRBORNE:
            return 0
        if not self.descending:
            return 1 if self._agl() < 1_500 else 0
        return sum(self.distance_to_go < d for d in (12, 8, 6, 4.5))

    def apply(self, command: str, value: int | None) -> None:
        """Imitate the aircraft's answer to a remote control command."""
        now = self.raw()
        name, _, word = command.rpartition("_")
        match command:
            case "gear_up" | "gear_down":
                self._set["gear_handle"] = float(command == "gear_down")
            case "flaps_more" | "flaps_less":
                step = 1 if command == "flaps_more" else -1
                self._set["flaps_index"] = min(4.0, max(0.0, now["flaps_index"] + step))
            case "ap_on" | "ap_off":
                self._set["ap_master"] = float(command == "ap_on")
            case "ap_heading_mode" | "ap_nav_mode" | "ap_approach_mode":
                for mode in ("heading", "nav", "approach"):
                    self._set[f"ap_{mode}_hold"] = float(command == f"ap_{mode}_mode")
            case "ap_heading" | "ap_altitude" | "ap_speed":
                self._set[f"{command}_target"] = float(value or 0)
            case "com1_standby" | "nav1_standby":
                self._radios[command] = (value or 0) / 1000
            case "com1_swap" | "nav1_swap":
                pair = [f"{name}_active", f"{name}_standby"]
                self._radios.update(zip(pair, [now[p] for p in reversed(pair)], strict=True))
            case "squawk":
                self._radios["transponder"] = float(int(str(value or 0), 16))
            case _ if word in ("on", "off"):  # lights and parking brake
                self._set[name] = float(word == "on")

    def raw(self) -> dict[str, float | str]:
        """Return the current state as raw SimConnect values."""
        return {**self._scripted(), **self._set}

    def _scripted(self) -> dict[str, float | str]:
        lat, lon = self._position()
        wind_dir, wind_kt = self._wind()
        oat = 15 - self._altitude / 1000 * 1.98
        tas = self._tas()
        parked = self.stage in (Stage.PARKED, Stage.SHUTDOWN)
        autopilot = not self.on_ground and self._agl() > 1_000
        clock = 10 * 3600 + self.elapsed
        gallons = self._fuel_kg / FUEL_KG_PER_GAL
        return {
            "title": "Airbus A320 Neo SkyDeck Mock",
            "latitude": lat,
            "longitude": lon,
            "altitude_msl": self._altitude,
            "altitude_agl": max(0.0, self._agl()),
            "on_ground": float(self.on_ground),
            "ias": self._ias,
            "tas": tas,
            "mach": tas / (38.967854 * math.sqrt(oat + 273.15)),
            "ground_speed": self._ground_speed(),
            "vertical_speed": self._vs,
            "heading_magnetic": (self._heading - MAGNETIC_VARIATION) % 360,
            "heading_true": self._heading,
            "pitch": -self._pitch,
            "bank": -self._bank,
            "g_force": self._g + self._touchdown_g + 0.005 * math.sin(self.elapsed * 3),
            "touchdown_velocity": self._touchdown_fps,
            "stall_warning": 0.0,
            "overspeed_warning": 0.0,
            "gear_retractable": 1.0,
            "gear_handle": float(self._gear_down()),
            "gear_extended": self._gear,
            "flaps_index": float(self._flaps()),
            "flaps_positions": 4.0,
            "parking_brake": float(parked),
            "engine_running": float(self._engines_running()),
            "ap_master": float(autopilot),
            "ap_autothrottle": float(not self.on_ground),
            "ap_heading_hold": 0.0,
            "ap_nav_hold": float(autopilot and self.distance_to_go > 10),
            "ap_approach_hold": float(autopilot and self.distance_to_go <= 10),
            "ap_altitude_hold": float(autopilot and abs(self._vs) < 100),
            "ap_heading_target": round((self._path_bearing() - MAGNETIC_VARIATION) % 360),
            "ap_altitude_target": 4_000.0 if self.descending else CRUISE_FT,
            "ap_speed_target": self._target_speed(self._agl()),
            "light_landing": float(not parked and self._altitude < 10_000),
            "light_taxi": float(self.stage in (Stage.TAXI_OUT, Stage.TAXI_IN)),
            "light_strobe": float(self.stage in (Stage.TAKEOFF, Stage.AIRBORNE, Stage.ROLLOUT)),
            "light_beacon": float(self._engines_running()),
            "light_nav": 1.0,
            "fuel_weight": self._fuel_kg / LB_TO_KG,
            "fuel_quantity": gallons,
            "fuel_capacity": FUEL_CAPACITY_GAL,
            "wind_direction": wind_dir % 360,
            "wind_speed": wind_kt,
            "oat": oat,
            "sim_rate": self.rate,
            "time_utc": clock % 86_400,
            "time_local": (clock + 7_200) % 86_400,
            **self._radios,
            "angle_of_attack": 0.0 if self.on_ground else max(2.0, 8 - (self._ias - 130) * 0.05),
            "afterburner": 0.0,
            "stall_speed_landing": 104.0,
        }


def flight_at(start: str) -> MockFlight:
    """Return a flight already advanced to a starting point.

    Args:
        start: ``parked``, ``takeoff``, ``cruise``, ``descent`` or ``approach``.
    """
    reached = {
        "parked": lambda f: True,
        "takeoff": lambda f: f.stage is Stage.TAKEOFF,
        "cruise": lambda f: f.stage is Stage.AIRBORNE and f._altitude > CRUISE_FT - 50,
        "descent": lambda f: f.stage is Stage.AIRBORNE and f.descending,
        "approach": lambda f: f.stage is Stage.AIRBORNE and f.distance_to_go < 8,
    }[start]
    flight = MockFlight()
    while not reached(flight):
        flight.step(STEP_S)
    return flight


MOCK_STARTS = ("parked", "takeoff", "cruise", "descent", "approach")


class MockSource(SimSource):
    """Plays the mock flight in real time or faster, then starts it again."""

    def __init__(
        self,
        on_sample: SampleCallback,
        on_status: StatusCallback,
        speed: float = 1.0,
        start: str = "parked",
        drop_every_s: float = 0.0,
    ) -> None:
        """Create the source.

        Args:
            on_sample: Receives raw values.
            on_status: Receives status changes.
            speed: Time multiplier.
            start: Where in the flight to begin.
            drop_every_s: Simulate losing the sim this often; 0 disables it.
        """
        super().__init__(on_sample, on_status)
        self._speed = speed
        self._start_at = start
        self._drop_every_s = drop_every_s

    def _run(self) -> None:
        flight = flight_at(self._start_at)
        # Shown as the sim rate, so that elapsed simulator time comes out right.
        flight.rate = self._speed
        rates = RatePolicy()
        behind = 0.0
        next_drop = time.monotonic() + self._drop_every_s
        paused = False
        while not self._stop.is_set():
            for command, value in self._waiting_commands():
                if command in ("pause", "resume"):
                    paused = command == "pause"
                else:
                    flight.apply(command, value)
            if self._drop_every_s and time.monotonic() >= next_drop:
                log.info("Mock: simulating a lost connection for %.0f s", DROP_S)
                self._set_status(SimStatus.WAITING)
                if self._stop.wait(DROP_S):
                    return
                next_drop = time.monotonic() + self._drop_every_s
            raw = flight.raw()
            self._set_status(SimStatus.PAUSED if paused else SimStatus.LIVE)
            self._on_sample(raw)
            interval = 1 / rates.rate(raw, time.monotonic())
            behind += 0.0 if paused else interval * self._speed
            while behind >= STEP_S:
                flight.step(STEP_S)
                behind -= STEP_S
            if flight.stage is Stage.SHUTDOWN and flight.stage_time > RESTART_S:
                log.info("Mock: starting a new flight")
                flight = MockFlight()
                flight.rate = self._speed
            self._stop.wait(interval)
