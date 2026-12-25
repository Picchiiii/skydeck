"""The voice co-pilot: does what the pilot says and answers aloud."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from skydeck.controls import ControlError, Controls
from skydeck.flight.checklists import ChecklistRunner
from skydeck.flight.dispatcher import Dispatcher
from skydeck.flight.tracker import FlightTracker
from skydeck.hub import Hub
from skydeck.sim.telemetry import Telemetry
from skydeck.voice.engine import Engine, LineCallback
from skydeck.voice.phrases import COMMANDS, Heard, grammar, plain, understand

log = logging.getLogger(__name__)

StartEngine = Callable[[str, str, LineCallback], Engine]

# Measured with synthetic voices: commands reach 0.84 and more in American English.
IGNORE_BELOW = 0.4
ASK_BELOW = 0.7
CONFIRM_S = 8.0
MAX_FLAP_STEPS = 5
YES, NO = {"yes", "affirm", "affirmative", "confirm", "confirmed"}, {"no", "negative"}

ERRORS = {
    "no_recognizer": (
        "Windows has no speech recognition for this language. In Windows Settings, open Time and"
        " language, Speech, and add English."
    ),
    "no_microphone": "No microphone found. Connect one and make it the default in Windows.",
    "stopped": "The Windows speech engine has stopped. Turn the voice co-pilot on again.",
}

LIGHT_NAMES = {
    "landing": "Landing lights", "taxi": "Taxi lights", "strobe": "Strobe lights",
    "beacon": "Beacon", "nav": "Navigation lights",
}  # fmt: skip
DONE = {
    "gear_up": "Gear up", "gear_down": "Gear down", "flaps_more": "Flaps out",
    "flaps_less": "Flaps in", "parking_brake_on": "Parking brake set",
    "parking_brake_off": "Parking brake released", "ap_on": "Autopilot on",
    "ap_off": "Autopilot off", "ap_heading_mode": "Heading mode",
    "ap_nav_mode": "Following the route", "ap_approach_mode": "Approach mode",
    "com1_swap": "Radio swapped", "nav1_swap": "Nav swapped",
    "pause": "Simulator paused", "resume": "Simulator running",
    **{
        f"light_{key}_{state}": f"{name} {state}"
        for key, name in LIGHT_NAMES.items()
        for state in ("on", "off")
    },
}  # fmt: skip


@dataclass(frozen=True)
class Reply:
    """An answer, for the screen and, if it differs, for the ear."""

    text: str
    say: str | None = None


def digits(value: float, length: int = 0) -> str:
    """Return a number to be read digit by digit."""
    return " ".join(f"{round(value):0{length}d}")


def describe(command: str, value: int | None) -> Reply:
    """Say what a command does."""
    match command:
        case "ap_heading":
            return Reply(f"Heading {value:03d}", f"Heading {digits(value, 3)}")
        case "ap_altitude":
            return Reply(f"Altitude {value:,} ft", f"Altitude {value:,} feet")
        case "ap_speed":
            return Reply(f"Speed {value} kt", f"Speed {digits(value)}")
        case "com1_standby" | "nav1_standby":
            name = "Com" if command == "com1_standby" else "Nav"
            whole, part = divmod(value or 0, 1000)
            part_text = f"{part:03d}".rstrip("0") or "0"
            return Reply(
                f"{name} standby {whole}.{part:03d}",
                f"{name} standby {digits(whole)} decimal {' '.join(part_text)}",
            )
        case "squawk":
            return Reply(f"Squawk {value:04d}", f"Squawk {digits(value or 0, 4)}")
    return Reply(DONE[command])


class VoiceCopilot:
    """Connects speech with the controls, the checklists and the flight data.

    Everything runs on the event loop. The engine's thread enters through
    ``call_soon_threadsafe``. Who may turn it on is checked before.
    """

    def __init__(
        self,
        hub: Hub,
        tracker: FlightTracker,
        checklists: ChecklistRunner,
        controls: Controls,
        dispatcher: Dispatcher,
        start_engine: StartEngine,
    ) -> None:
        self._hub = hub
        self._tracker = tracker
        self._checklists = checklists
        self._controls = controls
        self._dispatcher = dispatcher
        self._start_engine = start_engine
        self._engine: Engine | None = None
        self._session = 0
        self._busy = asyncio.Lock()  # One order at a time, in the order spoken.
        self._tasks: set[asyncio.Task[None]] = set()
        self.state = "off"  # off, starting, listening
        self._error: str | None = None
        self._heard: str | None = None
        self._last = Reply("")
        self._turn = 0
        self._forget()

    def _forget(self) -> None:
        self._waiting: tuple[Heard, float] | None = None  # an order to confirm
        self._reading: int | None = None  # checklist being read
        self._asked: int | None = None  # item waiting for an answer
        self._skipped: set[int] = set()

    # --- On and off -----------------------------------------------------------

    async def start(self) -> None:
        """Turn the microphone on.

        Raises:
            OSError: With a message for the user.
        """
        if self.state != "off":
            return
        self._forget()
        self._error = self._heard = None
        self._last = Reply("")
        self._session += 1
        session, loop = self._session, asyncio.get_running_loop()
        language = self._tracker.settings.voice_language
        text = grammar(self._checklists.all_titles(), language)
        self.state = "starting"
        self._show()

        def on_line(message: dict[str, Any]) -> None:
            try:
                loop.call_soon_threadsafe(self._receive, session, message)
            except RuntimeError:
                log.debug("SkyDeck is closing")

        try:
            self._engine = await asyncio.to_thread(self._start_engine, text, language, on_line)
        except OSError as error:
            log.warning("Voice co-pilot: %s", error)
            await self.stop(str(error))
            raise
        if session != self._session:  # Turned off meanwhile.
            await asyncio.to_thread(self._engine.stop)

    async def stop(self, error: str | None = None) -> None:
        """Turn the microphone off."""
        engine, self._engine = self._engine, None
        was_on, self.state = self.state != "off", "off"
        self._session += 1
        self._error = error
        self._forget()
        if was_on:
            log.info("Voice co-pilot: off")
            self._show()
        if engine:
            await asyncio.to_thread(engine.stop)

    def _receive(self, session: int, message: dict[str, Any]) -> None:
        """Handle a message of the engine."""
        if session != self._session:
            return
        if "error" in message:
            self._run(self.stop(ERRORS.get(message["error"], ERRORS["stopped"])))
        elif "ready" in message:
            log.info("Voice co-pilot: listening, %s", message["ready"])
            self.state = "listening"
            self._answer(Reply("I'm listening.", "Co-pilot is listening"))
        elif message.get("command") and message["confidence"] >= IGNORE_BELOW:
            self._run(self.hear(message["heard"], message["confidence"]))

    def _run(self, work: Any) -> None:
        task = asyncio.get_running_loop().create_task(work)
        self._tasks.add(task)  # The loop itself keeps only a weak reference.
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (error := task.exception()):
            log.error("Voice co-pilot failed", exc_info=error)

    # --- Conversation ---------------------------------------------------------

    async def hear(self, text: str, confidence: float = 1.0) -> None:
        """Act on recognised words.

        Args:
            text: The words.
            confidence: How sure the engine is, from 0 to 1.
        """
        heard = understand(text)
        if heard is None:
            return
        answering = self._reading is not None or self._waiting is not None
        if self._tracker.settings.voice_name_first and not (heard.named or answering):
            return
        if heard.intent == "answer" and not answering:
            return  # Loose words such as "set" mean nothing on their own.
        async with self._busy:
            if self.state == "off":
                return
            self._heard = text
            reply = await self._act(heard, confidence)
            if reply:
                self._answer(reply)
            if heard.intent == "sleep":
                self._run(self._sleep())

    async def _sleep(self) -> None:
        await asyncio.sleep(2)  # Long enough to say goodbye.
        await self.stop()

    def _answer(self, reply: Reply) -> None:
        self._last = reply
        self._turn += 1
        self._show()
        if self._engine:
            self._engine.say(reply.say or reply.text)

    async def _act(self, heard: Heard, confidence: float) -> Reply | None:
        now = asyncio.get_running_loop().time()
        waiting, self._waiting = self._waiting, None
        if waiting and now - waiting[1] < CONFIRM_S and heard.intent == "answer":
            return await self._order(waiting[0]) if self._said(YES) else Reply("Cancelled.")
        if heard.intent == "answer":
            if self._reading is None:
                return None
            return Reply("Standing by.") if self._said(NO) else self._checked()
        if self._is_order(heard):
            if confidence < ASK_BELOW:
                self._waiting = heard, now
                what = self._describe_order(heard)
                return Reply(f"{what.text}? Say affirm.", f"{what.say or what.text}. Confirm?")
            return await self._order(heard)
        if heard.intent.startswith("list"):
            return self._list(heard)
        if heard.intent == "again":
            return self._again()
        return await self._ask(heard.intent)

    def _said(self, words: set[str]) -> bool:
        return bool(words & set((self._heard or "").split()))

    # --- Orders ---------------------------------------------------------------

    @staticmethod
    def _is_order(heard: Heard) -> bool:
        return heard.intent in COMMANDS or heard.intent.startswith("fl")

    @staticmethod
    def _describe_order(heard: Heard) -> Reply:
        match heard.intent:
            case "flight_level":
                level = heard.number or 0
                return Reply(f"Flight level {level}", f"Flight level {digits(level, 3)}")
            case "flaps_to":
                return Reply(f"Flaps {heard.number}")
            case "flaps_up" | "flaps_full":
                return Reply(heard.intent.replace("_", " ").capitalize())
        return describe(heard.intent, heard.number)

    async def _order(self, heard: Heard) -> Reply:
        """Send a command, and tell what the aircraft made of it."""
        what = self._describe_order(heard)
        try:
            if heard.intent.startswith("flaps_") and heard.intent not in COMMANDS:
                result = await self._flaps(heard)
            elif heard.intent == "flight_level":
                result = await self._controls.run("ap_altitude", (heard.number or 0) * 100)
            else:
                result = await self._controls.run(heard.intent, heard.number)
        except ControlError as error:
            return Reply(f"Unable. {error}")
        log.info("Voice co-pilot: %s %s: %s", heard.intent, heard.number or "", result)
        if result == "unconfirmed":
            return Reply(f"{what.text}: sent, but the aircraft does not confirm it.")
        if heard.intent in ("flaps_more", "flaps_less") and (t := self._hub.telemetry):
            what = Reply(f"Flaps {t.flaps_index}" if t.flaps_index else "Flaps up")
        if result == "already":
            return Reply(f"{what.text} already.", f"{what.say or what.text}, already")
        return Reply(f"{what.text}.", what.say)

    async def _flaps(self, heard: Heard) -> str:
        """Move the flaps to a position, one step at a time."""
        t = self._hub.telemetry
        if t is None or t.flaps_index is None or not t.flaps_max:
            raise ControlError("The aircraft does not report its flaps. Say flaps out or flaps in.")
        if heard.intent == "flaps_up":
            wanted = 0
        elif heard.intent == "flaps_full":
            wanted = t.flaps_max
        else:
            wanted = heard.number or 0
            # On others, "flaps five" is a mark on the lever, not the fifth position.
            if wanted and t.flaps_max != 4:
                raise ControlError(
                    "Flap numbers work only with an Airbus lever. Say flaps out or flaps in."
                )
            if wanted > t.flaps_max:
                raise ControlError(f"The last position is {t.flaps_max}.")
        if t.flaps_index == wanted:
            return "already"
        for _ in range(max(MAX_FLAP_STEPS, t.flaps_max)):
            now = (self._hub.telemetry or t).flaps_index
            if now is None or now == wanted:
                break
            result = await self._controls.run("flaps_more" if now < wanted else "flaps_less")
            if result != "done":
                return result
        reached = (self._hub.telemetry or t).flaps_index
        return "done" if reached == wanted else "unconfirmed"

    # --- Checklists -----------------------------------------------------------

    def _list(self, heard: Heard) -> Reply | None:
        lists = self._checklists.snapshot()["lists"]
        if heard.intent == "list_stop":
            if self._reading is None:
                return Reply("No checklist is running.")
            title = lists[self._reading]["title"]
            self._forget()
            return Reply(f"{title} checklist stopped.")
        if heard.intent == "list_skip":
            if self._reading is None or self._asked is None:
                return Reply("No checklist is running.")
            self._skipped.add(self._asked)
            return self._challenge()
        if not lists:
            return Reply("Load an aircraft first.")
        number = self._find_list(lists, heard.list)
        if number is None:
            if heard.list:
                return Reply(f"This aircraft has no {heard.list} checklist.")
            return Reply("All checklists are complete.")
        self._forget()
        if lists[number]["complete"]:
            return Reply(f"The {lists[number]['title']} checklist is already complete.")
        self._reading = number
        self._checklists.open(number)
        return self._challenge(f"{lists[number]['title']} checklist. ")

    def _find_list(self, lists: list[dict[str, Any]], name: str | None) -> int | None:
        if name:
            titles = [plain(part["title"]) for part in lists]
            if name in titles:
                return titles.index(name)
            return next((i for i, title in enumerate(titles) if name in title), None)
        start = self._checklists.current
        return next((i for i in range(start, len(lists)) if not lists[i]["complete"]), None)

    def _items(self) -> list[dict[str, Any]]:
        lists = self._checklists.snapshot()["lists"]
        return lists[self._reading]["items"] if self._reading < len(lists) else []

    def _challenge(self, before: str = "") -> Reply:
        """Read the next open item, or finish the list."""
        items = self._items()
        for number, item in enumerate(items):
            if not item["done"] and number not in self._skipped:
                self._asked = number
                return Reply(
                    f"{before}{item['item']}: {item['action']}", f"{before}{item['item']}?"
                )
        title = self._checklists.snapshot()["lists"][self._reading]["title"]
        left = [items[n]["item"] for n in sorted(self._skipped) if not items[n]["done"]]
        self._forget()
        if left:
            return Reply(f"{before}{title} checklist done, except: {', '.join(left)}.")
        return Reply(f"{before}{title} checklist complete.")

    def _checked(self) -> Reply | None:
        """Tick the item the pilot has answered."""
        items = self._items()
        if self._asked is None or self._asked >= len(items):
            self._forget()
            return None
        item = items[self._asked]
        # The simulator is compared only with the open list.
        seen = self._checklists.current == self._reading
        if not item["done"] and seen and self._checklists.watches(self._reading, self._asked):
            return Reply(
                f"{item['item']}: the simulator does not show it as {item['action']}. Check again,"
                " or say skip.",
                f"I don't see that yet. {item['item']}, {item['action']}. Or say skip.",
            )
        if not item["done"]:
            self._checklists.tick(self._reading, self._asked, True)
        return self._challenge()

    def _again(self) -> Reply | None:
        if self._reading is not None and self._asked is not None:
            items = self._items()
            if self._asked < len(items):
                item = items[self._asked]
                return Reply(
                    f"{item['item']}: {item['action']}", f"{item['item']}. {item['action']}"
                )
        return self._last if self._last.text else None

    def update(self) -> None:
        """Go on with a checklist when the simulator shows the item as done."""
        if self._reading is None or self._asked is None or self._busy.locked():
            return
        items = self._items()
        if self._asked >= len(items):
            self._forget()  # Another aircraft was loaded.
        elif items[self._asked]["done"]:
            self._answer(self._challenge())

    # --- Questions ------------------------------------------------------------

    async def _ask(self, intent: str) -> Reply | None:
        match intent:
            case "ask_state":
                return Reply("Loud and clear.")
            case "thanks":
                return Reply("You're welcome.")
            case "sleep":
                return Reply("I have stopped listening.")
            case "ask_weather":
                spoken = await self._dispatcher.arrival_weather()
                return Reply(*spoken) if spoken else Reply("I have no weather for the destination.")
            case "ask_runway":
                best = await self._dispatcher.best_runway()
                if not best:
                    return Reply("I can't tell. I need a destination with weather.")
                name = best["runway"]
                side = {"L": " left", "C": " center", "R": " right"}.get(name[2:], "")
                along, across = best["headwind_kt"], best["crosswind_kt"]
                if along is None:
                    wind = "the wind is light and variable"
                else:
                    wind = f"{abs(along)} knots {'headwind' if along >= 0 else 'tailwind'}"
                    wind += f", {abs(across)} knots crosswind"
                return Reply(
                    f"Runway {name}: {wind}.", f"Runway {' '.join(name[:2])}{side}. {wind}"
                )
        t = self._hub.telemetry
        if t is None:
            return Reply("No flight is active.")
        return self._from_telemetry(intent, t) or self._from_trip(intent)

    def _from_telemetry(self, intent: str, t: Telemetry) -> Reply | None:
        units = self._tracker.settings.units
        unknown = Reply("The aircraft does not tell me.")
        match intent:
            case "ask_altitude":
                if t.alt_msl_ft is None:
                    return unknown
                feet = f"{round(t.alt_msl_ft, -2 if t.alt_msl_ft > 1000 else -1):,.0f}"
                return Reply(f"{feet} ft.", f"{feet} feet")
            case "ask_speed":
                if t.ias_kt is None:
                    return unknown
                return Reply(f"{t.ias_kt:.0f} kt.", f"{digits(t.ias_kt)} knots")
            case "ask_heading":
                if t.hdg_mag_deg is None:
                    return unknown
                degrees = round(t.hdg_mag_deg) % 360 or 360
                return Reply(f"Heading {degrees:03d}.", f"Heading {digits(degrees, 3)}")
            case "ask_fuel":
                if t.fuel_kg is None:
                    return unknown
                text = units.weight_text(round(t.fuel_kg, -1))
                return Reply(f"{text} of fuel.", spell_units(f"{text} of fuel."))
            case "ask_wind":
                if t.wind_dir_deg is None or t.wind_kt is None:
                    return unknown
                degrees = round(t.wind_dir_deg) % 360 or 360
                return Reply(
                    f"Wind {degrees:03d}° at {t.wind_kt:.0f} kt.",
                    f"Wind {digits(degrees, 3)} degrees, {t.wind_kt:.0f} knots",
                )
        return None

    def _from_trip(self, intent: str) -> Reply:
        trip = self._tracker.snapshot()
        to = trip["destination"]
        match intent:
            case "ask_next" if trip.get("next_fix"):
                distance = self._tracker.settings.units.distance_text(trip["next_fix_nm"])
                fix = trip["next_fix"]
                spoken = fix.lower() if fix.isalpha() and len(fix) == 5 else " ".join(fix)
                return Reply(f"{fix} in {distance}.", spell_units(f"{spoken} in {distance}."))
            case "ask_next":
                return Reply("No waypoint of a route is ahead.")
            case "ask_arrival" if to and trip.get("ete_min") is not None:
                distance = self._tracker.settings.units.distance_text(trip["distance_nm"])
                text = f"{minutes(trip['ete_min'])} to {to['icao']}, {distance}."
                place = to["city"] or to["name"]
                return Reply(text, spell_units(text.replace(to["icao"], place)))
            case "ask_arrival":
                return Reply("I can't tell before we fly to a destination.")
            case "ask_descent" if trip.get("tod_min") is not None:
                if trip["tod_min"] < 1:
                    return Reply("Now.")
                return Reply(f"In {minutes(trip['tod_min'])}.")
            case "ask_descent" if trip["phase"] == "descent":
                return Reply("We are descending already.")
            case "ask_descent":
                return Reply("I can tell when we are in cruise with a destination.")
        advice = trip.get("advice") or "Nothing right now."
        return Reply(advice, spell_units(advice))

    # --- Output ---------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """Return the message for browsers. ``turn`` counts the answers."""
        return {
            "state": self.state,
            "error": self._error,
            "heard": self._heard,
            "reply": self._last.text or None,
            "turn": self._turn,
        }

    def _show(self) -> None:
        self._hub.broadcast("voice", self.snapshot())


def minutes(value: float) -> str:
    """Return a duration such as ``1 hour 5 minutes``."""
    whole = max(1, round(value))
    hours, rest = divmod(whole, 60)
    parts = [(hours, "hour"), (rest, "minute")]
    return " ".join(f"{n} {name}{'' if n == 1 else 's'}" for n, name in parts if n)


SPOKEN_UNITS = {
    "ft/min": "feet per minute", "ft": "feet", "kg": "kilograms", "lb": "pounds",
    "NM": "miles", "km": "kilometers", "kt": "knots", "min": "minutes",
}  # fmt: skip


def spell_units(text: str) -> str:
    """Replace units after a number by words."""
    names = "|".join(map(re.escape, SPOKEN_UNITS))
    return re.sub(rf"(?<=\d )({names})\b", lambda m: SPOKEN_UNITS[m[1]], text)
