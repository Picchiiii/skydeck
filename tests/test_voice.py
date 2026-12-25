"""The voice co-pilot: phrases, conversation and API. The speech engine itself is a fake."""

import asyncio
import re
import sys
import xml.etree.ElementTree as ET
from functools import partial

import pytest

from skydeck.app import WEB_DIR, create_app
from skydeck.controls import CONTROLS, Controls
from skydeck.flight.checklists import ChecklistRunner, load_library
from skydeck.flight.dispatcher import Dispatcher
from skydeck.flight.tracker import FlightTracker
from skydeck.hub import Hub
from skydeck.settings import Settings
from skydeck.sim.mock import MockSource
from skydeck.sim.source import SimStatus
from skydeck.voice.copilot import DONE, VoiceCopilot, describe, minutes, spell_units
from skydeck.voice.engine import WindowsEngine
from skydeck.voice.phrases import COMMANDS, grammar, spoken_number, understand
from tests.helpers import CRUISING, NoStore
from tests.test_controls import browser

# --- Phrases ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("two seven zero", 270), ("two seventy", 270), ("zero nine zero", 90), ("two fifty", 250),
        ("two hundred fifty", 250), ("thirty five", 35), ("twelve thousand", 12_000),
        ("one two thousand five hundred", 12_500), ("niner thousand", 9_000),
        ("five thousand five hundred fifty", 5_550), ("zero", 0),
        ("thousand", None), ("hundred", None), ("two hundred hundred", None),
        ("one thousand two thousand", None), ("banana", None), ("", None),
    ],
)  # fmt: skip
def test_numbers_as_pilots_say_them(text, number):
    assert spoken_number(text) == number


@pytest.mark.parametrize(
    ("text", "intent", "number", "name"),
    [
        ("gear up", "gear_up", None, None),
        ("copilot positive climb gear up please", "gear_up", None, None),
        ("the landing lights on", "light_landing_on", None, None),
        ("set heading two seven zero degrees", "ap_heading", 270, None),
        ("set flight level three five zero", "flight_level", 350, None),
        ("flaps two", "flaps_to", 2, None),
        ("before takeoff checklist please", "list", None, "before takeoff"),
        ("checklist please", "list_now", None, None),
        ("next checklist", "list_now", None, None),
        ("stop checklist", "list_stop", None, None),
        ("what's our altitude", "ask_altitude", None, None),
        ("check", "answer", None, None),
        ("set com one two one decimal five", "com1_standby", 121_500, None),
        ("set com one one eight decimal seven zero five", "com1_standby", 118_705, None),
        ("set nav one one zero point nine", "nav1_standby", 110_900, None),
        ("set squawk two two zero one", "squawk", 2201, None),
        ("which runway should we use", "ask_runway", None, None),
    ],
)
def test_understanding(text, intent, number, name):
    heard = understand(text)
    assert (heard.intent, heard.number, heard.list) == (intent, number, name)
    assert heard.named is text.startswith("copilot")


def test_air_traffic_control_is_not_a_command():
    for text in (
        "descend and maintain five thousand", "turn left heading two seven zero",
        "climb flight level three five zero", "gear", "set heading hundred", "",
        "set com one one eight decimal hundred",
        "squawk two two zero one",
    ):  # fmt: skip
        assert understand(text) is None


def test_every_command_has_phrases_and_words():
    assert COMMANDS.keys() == CONTROLS.keys()
    for command, control in CONTROLS.items():
        assert describe(command, 118_500 if control.limits else None).text
    assert DONE.keys() <= CONTROLS.keys()


def test_grammar_is_valid_and_has_the_lists():
    text = grammar(["Before takeoff", "After-landing & taxi", "<b>"], "en-GB")
    root = ET.fromstring(text.split("\n", 1)[1])
    assert "after landing taxi" in text and "before takeoff" in text
    names = {"{http://www.w3.org/2001/06/grammar}rule"}
    assert {e.tag for e in root} == names and len(root) == 4


def test_examples_on_the_page_are_understood():
    page = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    bold = re.findall(r"<b>(.*?)</b>", re.search(r'class="phrases">(.*?)</ul>', page, re.S)[1])
    phrases = [p for text in bold for p in re.split(r"[.?]", text) if p.strip()]
    assert len(phrases) >= 9
    for phrase in phrases:
        assert understand(
            phrase.replace(",", "").replace("\N{RIGHT SINGLE QUOTATION MARK}", "'").strip()
        ), phrase


# --- Conversation ---------------------------------------------------------------


class Ears:
    """A speech engine that only remembers what it should say."""

    def __init__(self, grammar, language, on_line):
        self.language, self.on_line, self.said, self.stopped = language, on_line, [], False

    def say(self, text):
        self.said.append(text)

    def stop(self):
        self.stopped = True


class Obeys:
    """A source that does what it is told, if it can."""

    def __init__(self, hub, raw):
        self.hub, self.raw, self.sent = hub, raw, []

    def send(self, command, value):
        self.sent.append(command if value is None else (command, value))
        if command in ("flaps_more", "flaps_less"):
            self.raw["flaps_index"] += 1 if command == "flaps_more" else -1
        elif command in ("gear_up", "gear_down"):
            self.raw["gear_handle"] = float(command == "gear_down")
        elif command == "com1_standby":
            self.raw[command] = value / 1000
        elif command == "squawk":
            self.raw["transponder"] = float(int(str(value), 16))
        elif command.startswith("ap_") and value is not None:
            self.raw[f"{command}_target"] = float(value)
        self.hub.on_sample(self.raw)


class Cockpit:
    """Everything the co-pilot talks to."""

    def __init__(self, airports, **raw):
        self.hub = Hub()
        self.raw = {**CRUISING, "title": "Airbus A320 Neo Asobo", **raw}
        self.tracker = FlightTracker(airports, NoStore(), self.hub.broadcast)
        self.hub.tracker = self.tracker
        self.lists = ChecklistRunner(self.tracker, load_library(), self.hub.broadcast)
        self.hub.checklists = self.lists
        controls = Controls(self.hub)
        controls.source = self.source = Obeys(self.hub, self.raw)
        dispatcher = Dispatcher(self.tracker, lambda: None, self.hub.broadcast)
        self.voice = VoiceCopilot(self.hub, self.tracker, self.lists, controls, dispatcher, Ears)
        self.hub.voice = self.voice
        self.hub.on_status(SimStatus.LIVE)
        for _ in range(5):
            self.hub.on_sample(self.raw)

    async def ask(self, text, confidence=0.95):
        """Say something and return the answer."""
        before = self.voice.snapshot()["turn"]
        await self.voice.hear(text, confidence)
        after = self.voice.snapshot()
        return after["reply"] if after["turn"] > before else None


@pytest.fixture
def cockpit(airports, monkeypatch):
    monkeypatch.setattr("skydeck.controls.CONFIRM_S", 0.2)
    monkeypatch.setattr("skydeck.controls.CHECK_EVERY_S", 0.01)

    def talk(conversation, **raw):
        async def run():
            place = Cockpit(airports, **raw)
            await place.voice.start()
            place.voice.state = "listening"
            await conversation(place)
            return place

        return asyncio.run(run())

    return talk


def test_orders_are_done_and_answered(cockpit):
    async def talk(c):
        assert await c.ask("gear down") == "Gear down."
        assert await c.ask("gear down please") == "Gear down already."
        assert await c.ask("set heading two seven zero") == "Heading 270."
        assert c.voice._engine.said[-1] == "Heading 2 7 0"
        assert await c.ask("set flight level three five zero") == "Flight level 350."
        assert ("ap_altitude", 35_000) in c.source.sent
        assert await c.ask("flaps two") == "Flaps 2."
        assert c.source.sent[-2:] == ["flaps_more", "flaps_more"]
        assert await c.ask("flaps in") == "Flaps 1."
        assert await c.ask("flaps full") == "Flaps full."
        assert await c.ask("flaps up") == "Flaps up."
        assert await c.ask("flaps nine") == "Unable. The last position is 4."
        assert "does not confirm" in await c.ask("landing lights on")
        assert await c.ask("set speed nine") == "Unable. Enter a number from 40 to 600."
        assert (await c.ask("set parking brake")).startswith("Unable. Stop before")

    cockpit(talk)


def test_radios(cockpit):
    async def talk(c):
        assert await c.ask("set com one one eight decimal seven zero five") == (
            "Com standby 118.705."
        )
        assert c.voice._engine.said[-1] == "Com standby 1 1 8 decimal 7 0 5"
        assert await c.ask("set squawk zero four two one") == "Squawk 0421."
        assert c.hub.telemetry.squawk == 421
        assert "only the digits 0 to 7" in await c.ask("set squawk one two nine zero")
        assert "118.000 to 136.990 MHz" in await c.ask("set com one four one decimal five")

    cockpit(talk, com1_active=121.5, com1_standby=122.8, transponder=float(0x1200))


def test_the_rules_of_the_controls_apply(cockpit):
    async def talk(c):
        assert await c.ask("gear up") == "Unable. The gear stays down on the ground."
        assert c.source.sent == []

    cockpit(talk, on_ground=1.0, gear_handle=1.0, ground_speed=0.0)


def test_numbers_of_flaps_need_an_airbus_lever(cockpit):
    async def talk(c):
        assert "Airbus" in await c.ask("flaps five")
        assert await c.ask("flaps out") == "Flaps 1."

    cockpit(talk, flaps_positions=8.0)


def test_unclear_orders_are_confirmed_first(cockpit):
    async def talk(c):
        assert await c.ask("gear down", 0.55) == "Gear down? Say affirm."
        assert c.source.sent == []
        assert await c.ask("affirm") == "Gear down."
        assert await c.ask("gear up", 0.55) == "Gear up? Say affirm."
        assert await c.ask("negative") == "Cancelled."
        assert await c.ask("yes") is None  # nothing left to confirm
        assert c.source.sent == ["gear_down"]
        assert await c.ask("what is our speed", 0.55) == "240 kt."  # questions do no harm

    cockpit(talk)


def test_checklist_with_answers(cockpit):
    async def talk(c):
        assert (await c.ask("landing checklist please")).startswith("Landing checklist. ")
        lists = c.lists.snapshot()["lists"]
        items = next(p for p in lists if p["title"] == "Landing")["items"]
        number = next(i for i, p in enumerate(lists) if p["title"] == "Landing")
        for index, item in enumerate(items):
            state = c.voice.snapshot()["reply"]
            if c.voice._reading is None:
                break
            if index < c.voice._asked:
                continue
            assert item["item"] in state
            if c.lists.watches(number, index):
                assert "does not show it" in await c.ask("checked")
                assert await c.ask("negative") == "Standing by."
                await c.ask("skip")
            else:
                await c.ask("checked")
        assert "Landing checklist done, except: " in c.voice.snapshot()["reply"]
        assert await c.ask("checked") is None
        assert await c.ask("stop checklist") == "No checklist is running."

    cockpit(talk, gear_handle=0.0)


def test_checklist_goes_on_when_the_simulator_shows_it(cockpit):
    async def talk(c):
        await c.ask("landing checklist")
        while not c.lists.watches(c.voice._reading, c.voice._asked):
            await c.ask("checked")
        assert "gear" in c.voice.snapshot()["reply"].lower()
        turn = c.voice.snapshot()["turn"]
        c.voice.update()
        assert c.voice.snapshot()["turn"] == turn
        c.raw["gear_handle"] = 1.0
        c.raw["gear_extended"] = 1.0
        c.hub.on_sample(c.raw)
        c.voice.update()
        assert c.voice.snapshot()["turn"] == turn + 1
        assert await c.ask("say again") is not None

    cockpit(talk)


def test_unknown_checklists(cockpit):
    async def talk(c):
        c.voice._checklists.all_titles()
        await c.voice.hear("hover checklist")
        assert c.voice.snapshot()["reply"] == "This aircraft has no hover checklist."
        assert "checklist" in await c.ask("checklist please")
        assert "stopped" in await c.ask("stop checklist")

    cockpit(talk)


def test_questions(cockpit):
    async def talk(c):
        for question, answer in {
            "what's our altitude": "20,000 ft.", "how fast are we": "240 kt.",
            "how much fuel do we have": "4,540 kg of fuel.", "radio check": "Loud and clear.",
            "what is our heading": "The aircraft does not tell me.",
            "what's the wind": "The aircraft does not tell me.",
            "next waypoint": None, "tell me the next waypoint": "No waypoint of a route is ahead.",
            "what's the weather": None,
        }.items():  # fmt: skip
            assert await c.ask(question) == answer or answer is None
        assert c.voice._engine.said[2] == "4,540 kilograms of fuel."
        c.tracker.set_destination(c.tracker._airports.find("LSGG"))
        assert "to LSGG" in await c.ask("when do we land")
        assert "Geneva" in c.voice._engine.said[-1]
        assert await c.ask("what should i do")

    cockpit(talk)


def test_name_first_ignores_everything_else(cockpit):
    async def talk(c):
        c.tracker.change_settings(Settings(voice_name_first=True))
        assert await c.ask("gear down") is None and c.source.sent == []
        assert await c.ask("copilot gear down") == "Gear down."
        assert await c.ask("copilot landing checklist")
        assert await c.ask("checked")  # answers need no name

    cockpit(talk)


def test_engine_messages(airports):
    async def run():
        c = Cockpit(airports)
        await c.voice.start()
        ears = c.voice._engine
        assert ears.language == "en-US" and c.voice.state == "starting"
        ears.on_line({"ready": "en-US"})
        for message in (
            {"heard": "gear down", "confidence": 0.9, "command": False},
            {"heard": "gear down", "confidence": 0.2, "command": True},
            {"heard": "radio check", "confidence": 0.9, "command": True},
        ):
            ears.on_line(message)
        await asyncio.sleep(0.05)
        assert ears.said == ["Co-pilot is listening", "Loud and clear."]
        ears.on_line({"error": "no_microphone"})
        await asyncio.sleep(0.05)
        shot = c.voice.snapshot()
        assert shot["state"] == "off" and "No microphone" in shot["error"] and ears.stopped
        ears.on_line({"heard": "radio check", "confidence": 0.9, "command": True})
        await asyncio.sleep(0.02)
        assert len(ears.said) == 2  # the session is over

    asyncio.run(run())


def test_texts():
    assert minutes(65) == "1 hour 5 minutes" and minutes(0.2) == "1 minute"
    assert spell_units("Descend at 1,800 ft/min to 5,000 ft in 3 min.") == (
        "Descend at 1,800 feet per minute to 5,000 feet in 3 minutes."
    )


# --- API ------------------------------------------------------------------------


def test_the_microphone_needs_the_pin():
    source = partial(MockSource, start="cruise")
    app = create_app(source, mock=True, start_voice=Ears)
    with browser(app, "127.0.0.1") as pc, browser(app, "192.168.1.50") as phone, pc:
        switch = "/api/controls/voice"
        pc.put("/api/controls/pin", json={"pin": "2468"})
        assert phone.put(switch, json={"on": True}).status_code == 401
        phone.post("/api/controls/unlock", json={"pin": "2468"})
        assert phone.put(switch, json={"on": True}).json()["state"] == "starting"
        assert pc.put(switch, json={"on": False}).json()["state"] == "off"  # always allowed
        assert phone.put(switch, json={"on": True}).json()["state"] == "starting"
        pc.put("/api/controls/pin", json={"pin": "1357"})
        assert app.state.voice.state == "off"


def test_no_engine():
    def broken(*_):
        raise OSError("The voice co-pilot needs Windows.")

    app = create_app(MockSource, mock=True, start_voice=broken)
    with browser(app, "127.0.0.1") as pc, pc:
        pc.put("/api/controls/pin", json={"pin": "2468"})
        pc.post("/api/controls/unlock", json={"pin": "2468"})
        answer = pc.put("/api/controls/voice", json={"on": True})
        assert answer.status_code == 409 and "Windows" in answer.json()["detail"]


# --- The real engine ---------------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_windows_engine_reads_the_grammar(tmp_path):
    """Listen to a silent file: this checks the script and the grammar, without a microphone."""
    import threading
    import wave

    with wave.open(str(tmp_path / "silence.wav"), "wb") as file:
        file.setparams((1, 2, 16_000, 0, "NONE", ""))
        file.writeframes(bytes(32_000))
    messages, done = [], threading.Event()

    def on_line(message):
        messages.append(message)
        if "end" in message or "error" in message:
            done.set()

    titles = [p.title for f in load_library().files.values() for p in f.lists]
    engine = WindowsEngine(
        grammar(titles, "en-US"), "en-US", on_line, str(tmp_path / "silence.wav")
    )
    try:
        assert done.wait(30)
    finally:
        engine.stop()
    if messages[0] == {"error": "no_recognizer"}:
        pytest.skip("Windows has no American English speech recognition")
    assert messages[:2] == [{"ready": "en-US"}, {"end": True}]
