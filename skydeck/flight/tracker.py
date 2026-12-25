"""Follows a flight from gate to gate and produces everything the co-pilot shows."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Protocol

from skydeck.flight.alerts import Alert, AlertEngine, Situation
from skydeck.flight.cabin import Cabin, Passage
from skydeck.flight.geo import Airport, Airports, distance_nm
from skydeck.flight.landing import Landing, LandingAnalyzer
from skydeck.flight.phases import Phase, PhaseDetector
from skydeck.flight.plan import FlightPlan
from skydeck.flight.planning import (
    BurnMeter,
    minutes_to_descent,
    path_deviation_ft,
    required_vs_fpm,
)
from skydeck.flight.recording import Columns, Recording
from skydeck.flight.roster import Duty, Roster, operation, operation_name
from skydeck.flight.route import Progress, RouteTracker
from skydeck.settings import Settings, VSpeeds
from skydeck.sim.simvars import AircraftProfile, find_profile
from skydeck.sim.telemetry import Telemetry

log = logging.getLogger(__name__)

TRACK_SPACING_NM = 0.1
TRACK_LIMIT = 4_000
PATH_HINTS_BEYOND_NM = 8.0
TOO_EARLY_FT = -4_000.0
AUTOSAVE_S = 300.0


@dataclass(frozen=True, slots=True)
class FlightRecord:
    """One logbook entry."""

    id: str
    started_at: str
    aircraft: str | None
    departure: str | None
    arrival: str | None = None
    block_s: float = 0.0
    air_s: float = 0.0
    distance_nm: float = 0.0
    fuel_used_kg: float = 0.0
    max_alt_ft: float = 0.0
    complete: bool = False
    airline: str | None = None
    callsign: str | None = None


class FlightStore(Protocol):
    """Where the tracker saves results."""

    def save_flight(self, flight: FlightRecord) -> None:
        """Insert or update a flight."""

    def save_landing(self, flight_id: str, airport: str | None, landing: Landing) -> None:
        """Add a landing."""

    def save_recording(self, flight_id: str, columns: Columns) -> None:
        """Insert or replace the recording of a saved flight."""


@dataclass(slots=True)
class Trip:
    """Running values of the current flight."""

    record: FlightRecord
    burn: BurnMeter = field(default_factory=BurnMeter)
    recording: Recording = field(default_factory=Recording)
    unsaved_s: float = 0.0
    landed: bool = False
    flown: bool = False
    g_max: float | None = None  # in the air
    g_min: float | None = None


class FlightTracker:
    """Combines phase detection, navigation, alerts, landings and the logbook."""

    def __init__(
        self,
        airports: Airports,
        store: FlightStore,
        emit: Callable[[str, dict[str, Any]], None],
        default_plan: FlightPlan | None = None,
        roster: Roster | None = None,
        profiles: Sequence[AircraftProfile] = (),
    ) -> None:
        """Create the tracker.

        Args:
            airports: Airport database.
            store: Receives flights and landings.
            emit: Sends a message of the given type to all browsers.
            default_plan: Plan for every new flight; used in mock mode.
            roster: Flights to fly; landings tick them off.
            profiles: Aircraft profiles, for typical takeoff speeds.
        """
        self.settings = Settings()
        self._airports = airports
        self._profiles = list(profiles)
        self._typical = ("", VSpeeds())  # aircraft title and speeds of its profile
        self._store = store
        self._emit = emit
        self._default_plan = default_plan
        self.roster = Roster() if roster is None else roster  # An empty one is falsy.
        self.destination: Airport | None = None
        self.plan: FlightPlan | None = None
        self.finished_plan_id: str | None = None
        self._route: RouteTracker | None = None
        self._plan_speeds: VSpeeds | None = None
        self._ground_offset = 0.0
        self.session = 0  # counts loaded flights
        self._start_fresh()
        self.set_plan(default_plan)

    def _start_fresh(self) -> None:
        self.session += 1
        self._phases = PhaseDetector()
        self._landings = LandingAnalyzer()
        self._cabin = Cabin()
        self._alerts = AlertEngine()
        self._last: Telemetry | None = None
        self._trip: Trip | None = None
        self._arrived = False  # parked after a flight
        self.track: list[tuple[float, float]] = []
        self._spacing = TRACK_SPACING_NM

    # --- Input ----------------------------------------------------------------

    def update(self, t: Telemetry, dt: float) -> None:
        """Process a sample.

        Args:
            t: Telemetry.
            dt: Simulator seconds since the previous sample; 0 while paused.
        """
        if t.lat is None or t.lon is None or t.on_ground is None:
            return
        moved = 0.0
        if self._last:
            moved = distance_nm(self._last.lat, self._last.lon, t.lat, t.lon)
            jumped = moved > 5 + 3 * (t.gs_kt or 0) * dt / 3600
            if jumped or t.aircraft != self._last.aircraft:
                # A new flight was loaded, which can also happen while disconnected.
                log.info("New flight detected")
                self.save_progress()
                self._start_fresh()
                moved = 0.0

        # Some aircraft report several feet above ground while parked, because
        # the reference point is not at the wheels.
        if t.on_ground:
            self._ground_offset = t.alt_agl_ft or 0.0
        height = max(0.0, (t.alt_agl_ft or 0.0) - self._ground_offset)

        before = self._phases.phase
        phase = self._phases.update(t, height, dt)
        self._last = t
        if phase is None:
            return
        if phase is not before:
            log.info("Flight phase: %s", phase)
            self._phase_changed(t, phase)
        self._extend_track(t)
        if self._trip:
            self._advance(t, moved, height, dt)
        landing = self._landings.update(t, height, dt)
        if landing:
            self._landed(t, landing)
        situation = self._situation(t, phase, height)
        for alert in self._alerts.update(situation, dt):
            self._emit("alert", alert.to_dict())
        self._announce(t, phase, dt)

    def _announce(self, t: Telemetry, phase: Phase, dt: float) -> None:
        """Make the announcement to the passengers that is due."""
        wanted = self.settings.cabin
        if wanted == "off":
            return
        record = self._trip.record if self._trip else None
        if record or not self._arrived:
            operation = self._operation(record)
            self._cabin.airline = operation["name"] if operation["code"] else ""
        if wanted == "airline" and not self._cabin.airline:
            return
        planned = self.plan if record is None or self._plan_in_use(record) else None
        duty = self._duty(record)
        passage = Passage(
            phase=phase,
            airline=self._cabin.airline,
            callsign=planned.callsign if planned else duty.callsign if duty else "",
            destination=(self.destination.city or self.destination.name)
            if self.destination
            else "",
            altitude_ft=t.alt_msl_ft or 0.0,
            ete_min=self._navigation(t, phase)["ete_min"],
            local_time_s=t.time_local_s,
            flown=bool(record.air_s) if record else self._arrived,
        )
        if alert := self._cabin.update(passage, dt):
            self._emit("alert", alert.to_dict())

    def save_progress(self) -> None:
        """Save the current flight, so a crash or shutdown loses nothing."""
        if self._trip and self._trip.flown:
            self._trip.unsaved_s = 0.0
            self._store.save_flight(self._trip.record)
            self._store.save_recording(self._trip.record.id, self._trip.recording.copy())

    def set_destination(self, airport: Airport | None) -> None:
        """Change the destination, for example to divert.

        A plan to another airport stays loaded, but its route is not followed.
        """
        self.destination = airport

    def set_plan(self, plan: FlightPlan | None) -> None:
        """Use a plan, or remove the current one."""
        if plan is None and self.plan:
            self.finished_plan_id = self.plan.id  # Keeps it from being imported again.
        self.plan = plan
        self._route = plan.tracker() if plan else None
        self._plan_speeds = None
        self.destination = None
        if plan:
            to = plan.destination
            self.destination = self._airports.find(to.icao) or to.as_airport()
            if plan.takeoff:
                self._plan_speeds = VSpeeds(v1=plan.takeoff.v1, vr=plan.takeoff.vr)
        if self._trip:
            self._trip.record = self._with_airline(self._trip.record)
        if plan:
            self._next_flight()

    def _next_flight(self) -> None:
        """Get ready for new passengers after a flight."""
        if self._arrived:
            self._arrived, self._cabin = False, Cabin()

    def change_settings(self, changes: Settings) -> None:
        """Apply changed settings."""
        self.settings = self.settings.merged(changes)
        if changes.v_speeds:
            self._plan_speeds = None  # Speeds typed in later beat those of the plan.

    @property
    def phase(self) -> Phase | None:
        """Current phase of flight."""
        return self._phases.phase

    def airport(self, icao: str) -> Airport | None:
        """Return an airport by its code."""
        return self._airports.find(icao)

    @property
    def stall_kt(self) -> float | None:
        """Stall speed of the current aircraft in landing configuration."""
        return self._last.stall_landing_kt if self._last else None

    @property
    def flight_id(self) -> str | None:
        """Id of the current logbook entry."""
        return self._trip.record.id if self._trip else None

    @property
    def in_flight(self) -> bool:
        """Whether a flight is being logged, from the climb until parking."""
        return bool(self._trip and self._trip.flown)

    def minutes_to_descent(self) -> float | None:
        """Return minutes to the top of descent, in cruise."""
        if self._last is None or self.phase is None:
            return None
        return self._navigation(self._last, self.phase)["tod_min"]

    def minutes_to_arrival(self) -> float | None:
        """Return minutes to the destination, from the plan before departure."""
        if self._last and self.phase and not self._last.on_ground:
            return self._navigation(self._last, self.phase)["ete_min"]
        return self.plan.ete_min if self.plan else None

    def plan_values(self) -> dict[str, float | str | None]:
        """Return figures of the plan for the checklists; empty if it is for another flight."""
        speeds = self._speeds(self._last)[0] if self._last else VSpeeds()
        values: dict[str, float | str | None] = {"v1": speeds.v1, "vr": speeds.vr}
        if self.plan and (self._trip is None or self._plan_in_use(self._trip.record)):
            takeoff, fuel = self.plan.takeoff, self.plan.fuel
            values["cruise_ft"] = self.plan.cruise_ft
            values["fuel_kg"] = fuel.ramp if fuel else None
            values["fuel"] = self.settings.units.weight_text(fuel.ramp) if fuel else None
            if takeoff:
                values.update(v2=takeoff.v2, flaps=takeoff.flaps, flex_c=takeoff.flex_c)
        return values

    # --- Flight progress ------------------------------------------------------

    def _phase_changed(self, t: Telemetry, phase: Phase) -> None:
        if phase is Phase.PARKED:
            if self._trip and self._trip.landed:
                self._trip.record = replace(self._trip.record, complete=True)
                self.save_progress()
                self._trip = None
                if self.plan:
                    self.finished_plan_id = self.plan.id
                self.set_plan(self._default_plan)
                self._arrived = True
        elif self._trip is None:
            airport = self._airports.nearest(t.lat, t.lon) if t.on_ground else None
            record = FlightRecord(
                id=uuid.uuid4().hex,
                started_at=datetime.now(UTC).isoformat(timespec="seconds"),
                aircraft=t.aircraft,
                departure=airport.icao if airport else None,
            )
            self._trip = Trip(self._with_airline(record), flown=not t.on_ground)
            self._next_flight()
            self.track = []
            self._spacing = TRACK_SPACING_NM
        if phase is Phase.TAKEOFF and self._trip:
            self._trip.landed = False
        if phase is Phase.CLIMB and self._trip:
            # Saved from here on; a rejected takeoff is not a flight.
            self._trip.flown = True
            self.save_progress()

    def _plan_in_use(self, record: FlightRecord | None) -> bool:
        """Whether the plan belongs to this flight, and not to an earlier or later one."""
        if not self.plan or not record:
            return False
        if record.departure:
            return record.departure == self.plan.origin.icao
        # SkyDeck was started in the air: being near the route has to do.
        return bool(self._last and self._route.locate(self._last.lat, self._last.lon))

    def _with_airline(self, record: FlightRecord) -> FlightRecord:
        if not self._plan_in_use(record):
            return record
        return replace(
            record, airline=self.plan.airline or None, callsign=self.plan.callsign or None
        )

    def _advance(self, t: Telemetry, moved: float, height: float, dt: float) -> None:
        trip = self._trip
        trip.burn.update(t.fuel_kg, dt)
        record = trip.record
        trip.record = replace(
            record,
            block_s=record.block_s + dt,
            air_s=record.air_s + (0 if t.on_ground else dt),
            distance_nm=record.distance_nm + moved,
            fuel_used_kg=trip.burn.used_kg,
            max_alt_ft=max(record.max_alt_ft, t.alt_msl_ft or 0),
        )
        if not t.on_ground and t.g_force is not None:
            trip.g_max = max(t.g_force, t.g_force if trip.g_max is None else trip.g_max)
            trip.g_min = min(t.g_force, t.g_force if trip.g_min is None else trip.g_min)
        trip.recording.add(t, height, dt)
        trip.unsaved_s += dt
        if trip.unsaved_s >= AUTOSAVE_S:
            self.save_progress()

    def _landed(self, t: Telemetry, landing: Landing) -> None:
        airport = self._airports.nearest(t.lat, t.lon)
        icao = airport.icao if airport else None
        log.info("Landing: %d fpm, %s (%d)", landing.fpm, landing.label, landing.score)
        if self._trip:
            self._trip.landed = self._trip.flown = True
            self._trip.record = replace(self._trip.record, arrival=icao)
            self.save_progress()
            self._store.save_landing(self._trip.record.id, icao, landing)
            self.roster.flown(self._trip.record, self.settings.virtual_airlines)
        self._emit("landing", {**asdict(landing), "airport": icao})
        if self.settings.alerts.get("landing", True):
            text = f"{landing.label} landing, {landing.fpm} ft/min"
            say = f"{landing.label} landing. {landing.fpm} feet per minute"
            self._emit("alert", Alert("landing", "info", text, say).to_dict())

    def _extend_track(self, t: Telemetry) -> None:
        if self.track and distance_nm(*self.track[-1], t.lat, t.lon) < self._spacing:
            return
        self.track.append((round(t.lat, 5), round(t.lon, 5)))
        if len(self.track) > TRACK_LIMIT:
            # Long flights keep their whole trail, at half the detail.
            self.track = self.track[::2]
            self._spacing *= 2

    # --- Output ---------------------------------------------------------------

    def _speeds(self, t: Telemetry) -> tuple[VSpeeds, str | None]:
        """Return the takeoff speeds and their source: plan, settings, profile or None."""
        record, title = self._trip.record if self._trip else None, t.aircraft or ""
        if title != self._typical[0]:
            profile = find_profile(title, self._profiles)
            self._typical = (title, profile.v_speeds if profile else VSpeeds())
        in_use = record is None or self._plan_in_use(record)
        for source, speeds in (
            ("plan", self._plan_speeds if in_use else None),
            ("settings", self.settings.v_speeds.get(title)),
            ("profile", self._typical[1]),
        ):
            if speeds and (speeds.v1 or speeds.vr):
                return speeds, source
        return VSpeeds(), None

    def _progress(self, t: Telemetry) -> Progress | None:
        """Return the progress on the planned route, if it is being flown."""
        if not self._route or not self.destination:
            return None
        if self.destination.icao != self.plan.destination.icao:
            return None
        return self._route.locate(t.lat, t.lon)

    def _navigation(self, t: Telemetry, phase: Phase) -> dict[str, float | None]:
        """Return distance, time, descent and fuel figures; None where unknown."""
        burn = self._trip.burn.kg_per_hour if self._trip else None
        speed, altitude = t.gs_kt or 0.0, t.alt_msl_ft
        result: dict[str, float | None] = {
            "distance_nm": None,
            "ete_min": None,
            "tod_min": None,
            "path_deviation_ft": None,
            "required_vs_fpm": None,
            "burn_kgh": burn,
            "endurance_min": t.fuel_kg / burn * 60 if burn and t.fuel_kg is not None else None,
            "fuel_at_destination_kg": None,
        }
        to = self.destination
        if not to:
            return result
        progress = self._progress(t)
        distance = progress.remaining_nm if progress else distance_nm(t.lat, t.lon, to.lat, to.lon)
        result["distance_nm"] = distance
        if t.on_ground or speed < 30 or altitude is None:
            return result
        hours = distance / speed
        result["ete_min"] = hours * 60
        if phase not in (Phase.CRUISE, Phase.DESCENT, Phase.APPROACH):
            return result  # Climb altitude and fuel burn say nothing about the arrival.
        if phase is Phase.CRUISE:
            result["tod_min"] = minutes_to_descent(altitude, to.elevation_ft, distance, speed)
        if distance > PATH_HINTS_BEYOND_NM:
            result["path_deviation_ft"] = path_deviation_ft(altitude, to.elevation_ft, distance)
            result["required_vs_fpm"] = required_vs_fpm(altitude, to.elevation_ft, distance, speed)
        if burn is not None and t.fuel_kg is not None:
            result["fuel_at_destination_kg"] = t.fuel_kg - burn * hours
        return result

    def _situation(self, t: Telemetry, phase: Phase, height: float) -> Situation:
        nav = self._navigation(t, phase)
        in_use = self._trip and self._plan_in_use(self._trip.record)
        fuel = self.plan.fuel if in_use else None
        # After a diversion, the fuel for the alternate may be used.
        planned = fuel and self.destination and self.destination.icao == self.plan.destination.icao
        return Situation(
            t=t,
            phase=phase,
            height_ft=height,
            settings=self.settings,
            speeds=self._speeds(t)[0],
            tod_min=nav["tod_min"],
            fuel_at_destination_kg=nav["fuel_at_destination_kg"],
            plan_reserve_kg=fuel.reserve if fuel else None,
            plan_minimum_kg=fuel.reserve + fuel.alternate if planned else None,
        )

    def snapshot(self) -> dict[str, Any]:
        """Return the co-pilot panel content."""
        t, phase = self._last, self._phases.phase
        if t is None or phase is None:
            return {"phase": None, "destination": self._destination_dict(), **self._plan_dict()}
        nav = self._navigation(t, phase)
        speeds, speeds_source = self._speeds(t)
        record = self._trip.record if self._trip else None
        progress = None if t.on_ground else self._progress(t)
        return {
            "phase": phase.value,
            "flight_id": record.id if record else None,
            "departure": self._departure(record, progress),
            "destination": self._destination_dict(),
            **self._plan_dict(),
            "operation": self._operation(record),
            "next_fix": progress.next.ident if progress else None,
            "next_fix_nm": round(progress.next_nm, 1) if progress else None,
            "air_min": round(record.air_s / 60) if record else 0,
            "g_max": self._trip.g_max if self._trip else None,
            "g_min": self._trip.g_min if self._trip else None,
            "route_done": self._route_done(t, record, progress, nav["ete_min"]),
            **{k: None if v is None else round(v, 1) for k, v in nav.items()},
            "v_speeds": speeds.model_dump(),
            "v_speeds_source": speeds_source,
            "advice": self._advice(t, phase, nav),
        }

    def _advice(self, t: Telemetry, phase: Phase, nav: dict[str, float | None]) -> str:
        if phase is Phase.TAXI and self._trip and self._trip.landed:
            return "Taxi to parking."
        if self.plan and phase in (Phase.PARKED, Phase.TAXI):
            origin = self.plan.origin
            if distance_nm(t.lat, t.lon, origin.lat, origin.lon) > 10:
                return f"Your plan starts at {origin.icao}, but you are somewhere else."
            fuel = self.plan.fuel
            low = fuel and t.fuel_kg is not None and t.fuel_kg < 0.97 * fuel.ramp
            if low and phase is Phase.PARKED:
                units = self.settings.units
                return (
                    f"Load {units.weight_text(fuel.ramp)} of fuel. "
                    f"You have {units.weight_text(t.fuel_kg)}."
                )
        if phase is Phase.PARKED and not self.destination and (duty := self.roster.next()):
            return f"Next on your roster: {duty.origin} to {duty.destination}."
        return advise(t, phase, nav, self.destination, self._speeds(t)[0])

    def _departure(self, record: FlightRecord | None, progress: Progress | None) -> str | None:
        """Return where the flight began, from the plan if SkyDeck joined it in the air."""
        if record and record.departure:
            return record.departure
        return self.plan.origin.icao if self.plan and progress else None

    def _route_done(
        self,
        t: Telemetry,
        record: FlightRecord | None,
        progress: Progress | None,
        ete_min: float | None,
    ) -> float | None:
        """Return the finished share of the trip from 0 to 1, or None if unknown."""
        if not self.destination:
            return None
        if t.on_ground:
            return 1.0 if record and record.air_s else 0.0
        if progress and self._route and self._route.total_nm:
            return round(max(0.0, 1 - progress.remaining_nm / self._route.total_nm), 3)
        if record and record.departure and ete_min is not None:
            # By time, because the way flown so far was rarely a straight line.
            flown = record.air_s / 60
            return round(flown / (flown + ete_min), 3) if flown + ete_min else 0.0
        return None

    def _duty(self, record: FlightRecord | None) -> Duty | None:
        """Return the roster entry of the current flight."""
        if record and (duty := self.roster.of_flight(record.id)):
            return duty
        source = record if self._plan_in_use(record) or not self.plan else self.plan
        origin = record.departure if record else None
        if not origin and self.plan:
            origin = self.plan.origin.icao
        return self.roster.find(
            origin,
            self.destination.icao if self.destination else None,
            source.airline if source else None,
            source.callsign if source else None,
            self.settings.virtual_airlines,
        )

    def _operation(self, record: FlightRecord | None) -> dict[str, Any]:
        """Return who the current flight is for."""
        duty, airlines = self._duty(record), self.settings.virtual_airlines
        airline = record.airline if record else self.plan.airline if self.plan else None
        code = operation(airline, duty, None, airlines)
        return {"code": code, "name": operation_name(code, airlines), "rostered": bool(duty)}

    def _plan_dict(self) -> dict[str, str | None]:
        return {
            "plan_id": self.plan.id if self.plan else None,
            "callsign": self.plan.callsign or None if self.plan else None,
        }

    def _destination_dict(self) -> dict[str, Any] | None:
        return asdict(self.destination) if self.destination else None


def advise(
    t: Telemetry,
    phase: Phase,
    nav: dict[str, float | None],
    destination: Airport | None,
    speeds: VSpeeds,
) -> str:
    """Return one sentence on what matters right now."""
    tod, deviation, needed = nav["tod_min"], nav["path_deviation_ft"], nav["required_vs_fpm"]
    match phase:
        case Phase.PARKED | Phase.TAXI:
            if t.parking_brake and phase is Phase.TAXI:
                return "Release the parking brake."
            if destination is None:
                return "Set your destination on the map to get descent and fuel guidance."
            if speeds.vr is None:
                return "Set V1 and rotate speeds in Settings to hear them on takeoff."
            return f"Ready for {destination.icao}."
        case Phase.TAKEOFF:
            if t.on_ground:
                return "Keep the runway centreline."
            gear_out = t.gear_retractable is not False and t.gear_down
            return "Positive climb, gear up." if gear_out else "Climb away."
        case Phase.APPROACH:
            missing = []
            if t.gear_retractable is not False and t.gear_down is False:
                missing.append("gear")
            if t.flaps_max and not t.flaps_index:
                missing.append("flaps")
            return (
                f"Not set for landing: {' and '.join(missing)}." if missing else "Set for landing."
            )
        case Phase.LANDED:
            return "Slow to taxi speed before leaving the runway."
    if destination is None:
        return "Set your destination on the map to get descent and fuel guidance."
    if phase is Phase.DESCENT and deviation is not None and needed is not None:
        if deviation < TOO_EARLY_FT:
            return f"Too early to descend for {destination.icao}. Level off if you can."
        rate = f"Descend at {round(-needed, -2):,.0f} ft/min to arrive on time."
        if abs(deviation) < 500:
            return f"On the descent path. {rate}"
        side = "above" if deviation > 0 else "below"
        return f"{round(abs(deviation), -2):,.0f} ft {side} the descent path. {rate}"
    if phase is Phase.CLIMB:
        to_go = (t.ap_altitude_target_ft or 0) - (t.alt_msl_ft or 0)
        if to_go > 300:
            return f"{round(to_go, -2):,.0f} ft to go to {t.ap_altitude_target_ft:,.0f} ft."
        return "Climb to your cruising altitude."
    if tod is not None:
        if tod > 0:
            return f"Top of descent in {max(1, round(tod))} min."
        if needed is not None:
            return f"Past the top of descent. Descend at {round(-needed, -2):,.0f} ft/min."
    return "Continue to the airport." if phase is Phase.DESCENT else "Cruise on course."
