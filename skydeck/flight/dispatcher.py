"""Fetches flight plans and weather, partly by itself.

While the aircraft is parked, new SimBrief plans are imported automatically.
Before the descent, the co-pilot reads the arrival weather.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

from skydeck.flight.alerts import Alert
from skydeck.flight.phases import Phase
from skydeck.flight.plan import FlightPlan, parse_simbrief
from skydeck.flight.runways import Runways, compare
from skydeck.flight.tracker import FlightTracker
from skydeck.flight.weather import decode_metar, decode_taf, now, spoken_weather
from skydeck.online import OnlineError, get_json

log = logging.getLogger(__name__)

SIMBRIEF_URL = "https://www.simbrief.com/api/xml.fetcher.php"
WEATHER_URL = "https://aviationweather.gov/api/data"

TICK_S = 5.0
SYNC_INTERVAL_S = 120.0
WEATHER_AGE_S = 300.0
MAX_PLAN_AGE_S = 24 * 3600
BRIEF_BEFORE_TOD_MIN = 10.0

GetJson = Callable[[str, dict[str, str], str], Awaitable[tuple[int, Any]]]


class Dispatcher:
    """Connects the tracker to SimBrief and aviationweather.gov."""

    def __init__(
        self,
        tracker: FlightTracker,
        plan_changed: Callable[[], None],
        emit: Callable[[str, dict[str, Any]], None],
        fetch: GetJson = get_json,
    ) -> None:
        """Create the dispatcher.

        Args:
            tracker: Receives imported plans.
            plan_changed: Called after a plan was imported.
            emit: Sends a message to all browsers.
            fetch: Replaced in tests.
        """
        self._tracker = tracker
        self._plan_changed = plan_changed
        self._emit = emit
        self._fetch = fetch
        self._next_sync = 0.0
        self._runways = Runways()
        self._briefed: str | None = None
        self._known = self._plan_state()
        self._weather: dict[str, tuple[float, dict[str, Any]]] = {}

    def _plan_state(self) -> tuple[str | None, str | None]:
        plan = self._tracker.plan
        return plan.id if plan else None, self._tracker.finished_plan_id

    def _watch_plan(self) -> None:
        """Save it when the tracker has put a flown plan aside."""
        state = self._plan_state()
        if state != self._known:
            self._known = state
            self._plan_changed()

    # --- SimBrief ---------------------------------------------------------------

    async def fetch_plan(self) -> FlightPlan:
        """Fetch the user's latest SimBrief plan.

        Raises:
            OnlineError: With a message for the user.
        """
        user = self._tracker.settings.simbrief_user.strip()
        if not user:
            raise OnlineError("Enter your SimBrief username first.")
        # SimBrief accounts can be named by a numeric pilot ID as well.
        key = "userid" if user.isdigit() else "username"
        status, answer = await self._fetch(SIMBRIEF_URL, {key: user, "json": "v2"}, "SimBrief")
        if status != 200 or not isinstance(answer, dict):
            detail = answer.get("fetch", {}).get("status", "") if isinstance(answer, dict) else ""
            if "Unknown UserID" in detail:
                raise OnlineError(f"SimBrief does not know the user {user}.")
            raise OnlineError(f"SimBrief: {re.sub('^Error: ', '', detail) or 'no plan found'}")
        try:
            return parse_simbrief(answer)
        except ValueError as error:
            log.exception("Could not read the SimBrief plan")
            raise OnlineError("This SimBrief plan could not be read.") from error

    async def import_plan(self) -> FlightPlan:
        """Fetch the latest plan and use it."""
        plan = await self.fetch_plan()
        self._tracker.set_plan(plan)
        self._plan_changed()
        return plan

    async def _sync(self) -> None:
        """Import a new plan while parked, without the user doing anything."""
        settings, tracker = self._tracker.settings, self._tracker
        if not (settings.simbrief_user and settings.simbrief_auto):
            return
        if tracker.phase is not Phase.PARKED or time.monotonic() < self._next_sync:
            return
        self._next_sync = time.monotonic() + SYNC_INTERVAL_S
        try:
            plan = await self.fetch_plan()
        except OnlineError as error:
            log.info("Automatic SimBrief import: %s", error)
            return
        current = tracker.plan
        is_new = plan.id != tracker.finished_plan_id and (
            current is None or (plan.id != current.id and plan.created_at > current.created_at)
        )
        # The user may have started to taxi in the meantime.
        if is_new and tracker.phase is Phase.PARKED and now() - plan.created_at < MAX_PLAN_AGE_S:
            log.info("New SimBrief plan: %s", plan.callsign)
            tracker.set_plan(plan)
            self._plan_changed()
            text = f"Plan loaded: {plan.callsign} to {plan.destination.icao}"
            say = f"Flight plan loaded. {plan.origin.icao} to {plan.destination.icao}"
            if settings.alerts.get("plan", True):
                self._emit("alert", Alert("plan", "info", text, say).to_dict())

    # --- Weather ----------------------------------------------------------------

    async def _reports(self, codes: list[str]) -> dict[str, dict[str, Any]]:
        """Return raw METAR and TAF by airport, from memory when recent."""
        fresh = time.monotonic() - WEATHER_AGE_S
        missing = [c for c in codes if self._weather.get(c, (float("-inf"),))[0] < fresh]
        if missing:
            query = {"ids": ",".join(missing), "format": "json"}
            answers = await asyncio.gather(
                *(self._fetch(f"{WEATHER_URL}/{k}", query, "the weather service") for k in KINDS)
            )
            found: dict[str, dict[str, Any]] = {code: {} for code in missing}
            for kind, (status, reports) in zip(KINDS, answers, strict=True):
                if status not in (200, 204):
                    raise OnlineError("The weather service is not working right now.")
                for report in reports or []:
                    # The newest report comes first.
                    found.get(report.get("icaoId"), {}).setdefault(kind, report)
            for code, reports in found.items():
                self._weather[code] = (time.monotonic(), reports)
        return {code: self._weather[code][1] for code in codes}

    async def briefing(self) -> dict[str, Any]:
        """Return the plan and the weather at its airports.

        Weather problems are reported in ``error``, so the plan stays usable.
        """
        tracker = self._tracker
        plan = tracker.plan
        stops: list[tuple[str, str, str, str]] = []
        if plan:
            stops = [
                (role, a.icao, a.name, a.runway)
                for role, a in (
                    ("Departure", plan.origin),
                    ("Destination", plan.destination),
                    ("Alternate", plan.alternate),
                )
                if a
            ]
        elif tracker.destination:
            stops = [("Destination", tracker.destination.icao, tracker.destination.name, "")]
        result: dict[str, Any] = {
            "plan": plan.model_dump() if plan else None,
            "weather": [],
            "error": None,
        }
        if not stops:
            return result
        try:
            reports = await self._reports([icao for _, icao, _, _ in stops])
        except OnlineError as error:
            result["error"] = str(error)
            return result
        ete = tracker.minutes_to_arrival()
        arrival = None if ete is None else now() + round(ete * 60)
        for role, icao, name, runway in stops:
            metar, taf = reports[icao].get("metar"), reports[icao].get("taf")
            landing = None if role == "Departure" else self.landing_runways(icao, metar, runway)
            result["weather"].append(
                {
                    "landing": landing,
                    "role": role,
                    "icao": icao,
                    "name": name,
                    "metar": decode_metar(metar, runway, tracker.settings.units) if metar else None,
                    "taf": decode_taf(taf, None if role == "Departure" else arrival)
                    if taf
                    else None,
                }
            )
        return result

    def landing_runways(
        self, icao: str, metar: dict[str, Any] | None, planned: str = ""
    ) -> dict[str, Any] | None:
        """Compare the runways of an airport, or return None if none are known."""
        ends = self._runways.at(icao)
        if not ends:
            return None
        airport = self._tracker.airport(icao)
        elevation = airport.elevation_ft if airport else 0
        return compare(ends, elevation, metar, self._tracker.stall_kt, planned)

    async def best_runway(self) -> dict[str, Any] | None:
        """Return the best runway at the destination for the current wind, if known."""
        tracker = self._tracker
        destination = tracker.destination
        if not destination:
            return None
        try:
            metar = (await self._reports([destination.icao]))[destination.icao].get("metar")
        except OnlineError as error:
            log.info("Best runway: %s", error)
            return None
        filed = tracker.plan.destination if tracker.plan else None
        planned = filed.runway if filed and filed.icao == destination.icao else ""
        landing = self.landing_runways(destination.icao, metar, planned)
        return next((r for r in landing["runways"] if r["best"]), None) if landing else None

    async def arrival_weather(self) -> tuple[str, str] | None:
        """Return the weather at the destination to show and to speak, if known."""
        destination = self._tracker.destination
        if not destination:
            return None
        try:
            metar = (await self._reports([destination.icao]))[destination.icao].get("metar")
        except OnlineError as error:
            log.info("Arrival weather: %s", error)
            return None
        if not metar:
            return None
        place, units = destination.city or destination.name, self._tracker.settings.units
        text = f"{destination.icao}: {decode_metar(metar)['text']}"
        return text, spoken_weather(metar, place, units)

    async def _brief_arrival(self) -> None:
        """Read the arrival weather once, shortly before the descent."""
        tracker = self._tracker
        destination, flight = tracker.destination, tracker.flight_id
        if not destination or not flight or self._briefed == flight + destination.icao:
            return
        tod = tracker.minutes_to_descent()
        near = tracker.phase is Phase.CRUISE and tod is not None and tod < BRIEF_BEFORE_TOD_MIN
        if not (near or tracker.phase is Phase.DESCENT):
            return
        self._briefed = flight + destination.icao  # Also after an error: once is enough.
        if not tracker.settings.alerts.get("arrival_weather", True):
            return
        if weather := await self.arrival_weather():
            self._emit("alert", Alert("arrival_weather", "info", *weather).to_dict())

    async def run(self) -> None:
        """Work in the background until cancelled."""
        while True:
            try:
                self._watch_plan()
                await self._sync()
                await self._brief_arrival()
            except Exception:
                log.exception("Dispatcher failed; trying again")
            await asyncio.sleep(TICK_S)


KINDS = ("metar", "taf")
