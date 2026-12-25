"""What the voice co-pilot understands.

Every phrase is written once, in a small notation, and turned into both the grammar
for the speech engine and the pattern that reads its result:

    gear up            these words
    [the]              may be left out
    (set|raise)        one of these
    {number}           a spoken number, such as "two seven zero" or "two fifty"
    {list}             the name of a checklist
    {fraction}         digits after the decimal point
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from xml.sax.saxutils import escape

DIGITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "niner": 9,
}  # fmt: skip
TEENS = {
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}  # fmt: skip
TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}  # fmt: skip
NUMBER_WORDS = [*DIGITS, *TEENS, *TENS, "hundred", "thousand"]
MAX_NUMBER_WORDS = 6

LIGHTS = {
    "light_landing": "landing", "light_taxi": "taxi", "light_strobe": "strobe",
    "light_beacon": "beacon", "light_nav": "(navigation|nav)",
}  # fmt: skip

NAME = "(copilot|sky deck)"

# No "to" before numbers: it cannot be told apart from "two".
# Kept different from what air traffic control says, because it may come out of the
# loudspeakers: "set altitude", but not "climb to".
COMMANDS: dict[str, tuple[str, ...]] = {
    "gear_up": ("[positive (climb|rate)] [landing] gear up", "raise [the] [landing] gear"),
    "gear_down": ("[landing] gear down", "lower [the] [landing] gear"),
    "flaps_more": ("flaps out", "(extend|lower) [the] flaps", "next flaps"),
    "flaps_less": ("flaps in", "(retract|raise) [the] flaps"),
    "parking_brake_on": ("[set] parking brake [set|on]",),
    "parking_brake_off": ("parking brake (off|released)", "release [the] parking brake"),
    **{
        f"{key}_{state}": (f"[the] {name} (light|lights) {state}", f"{name} {state}")
        for key, name in LIGHTS.items()
        for state in ("on", "off")
    },
    "ap_on": ("(autopilot|auto pilot) (on|engage)", "engage [the] (autopilot|auto pilot)"),
    "ap_off": (
        "(autopilot|auto pilot) (off|disconnect)", "disconnect [the] (autopilot|auto pilot)",
    ),
    "ap_heading_mode": ("heading mode",),
    "ap_nav_mode": ("(navigation|nav) mode", "follow [the] (route|flight plan)"),
    "ap_approach_mode": ("approach mode", "arm [the] approach"),
    "ap_heading": ("set heading {number} [degrees]",),
    "ap_altitude": ("set altitude {number} [feet]",),
    "ap_speed": ("set speed {number} [knots]",),
    "com1_standby": ("set (com|radio) {number} (decimal|point) {fraction}",),
    "com1_swap": ("swap [the] (com|radio|radios)",),
    "nav1_standby": ("set nav {number} (decimal|point) {fraction}",),
    "nav1_swap": ("swap [the] nav",),
    "squawk": ("set squawk {number}",),
    "pause": ("pause [the] (simulator|game|flight)",),
    "resume": ("(continue|resume) [the] (simulator|game|flight)",),
}  # fmt: skip

QUESTION = "(what is|what's|say|tell me) [our|the|my]"
OTHER: dict[str, tuple[str, ...]] = {
    "flight_level": ("set flight level {number}",),
    "flaps_to": ("[set] flaps {number}",),
    "flaps_up": ("flaps up",),
    "flaps_full": ("flaps full", "full flaps"),
    # Checklists
    "list_now": ("[start|open|read] [the] [next] checklist",),
    "list_stop": ("(stop|cancel|end) [the] checklist",),
    "list_skip": ("skip [it|this|that]", "next item"),
    "answer": (
        "(check|checked|set|done|on|off|up|down|complete|completed|confirmed|armed|closed)",
        "(available|stable|released|retracted|entered|ready|clear|removed|idle)",
        "(set and checked|on and checked|as needed|planned|tested)",
        "(yes|affirm|affirmative|confirm|no|negative)",
    ),
    "again": ("say again", "(repeat|repeat that)"),
    # Questions
    "ask_altitude": (f"{QUESTION} altitude", "how high are we"),
    "ask_speed": (f"{QUESTION} [air] speed", "how fast are we"),
    "ask_heading": (f"{QUESTION} heading",),
    "ask_fuel": (f"{QUESTION} fuel", "how much fuel [do we have|is left]"),
    "ask_wind": (f"{QUESTION} wind",),
    "ask_arrival": (
        f"{QUESTION} (time to go|arrival time)", "when do we (arrive|land)",
        "how (long|far) [is it] to go",
    ),
    "ask_next": (f"{QUESTION} next waypoint",),
    "ask_descent": (f"{QUESTION} top of descent", "when do we descend"),
    "ask_advice": ("what (now|next)", "what should i do [now]", "any advice"),
    "ask_weather": (
        f"{QUESTION} [destination|arrival] weather",
        "how is the weather [at [the] destination]",
    ),
    "ask_runway": (
        "(which|what) runway [is best|(do|should) we use]",
        f"{QUESTION} best runway",
    ),
    "ask_state": ("(are you there|radio check|hello)",),
    "thanks": ("(thanks|thank you)",),
    "sleep": ("(stop listening|go to sleep)",),
    # Last, because {list} would also match "stop" in "stop checklist".
    "list": ("[start|open|read] [the] {list} checklist",),
}  # fmt: skip
PHRASES = {**COMMANDS, **OTHER}


@dataclass(frozen=True)
class Heard:
    """What the user wants.

    Attributes:
        intent: Key of ``PHRASES``.
        number: Value of a ``{number}``.
        list: Name of a checklist in the user's words.
        named: Whether the user said "co-pilot" first.
    """

    intent: str
    number: int | None = None
    list: str | None = None
    named: bool = False


def spoken_number(text: str) -> int | None:
    """Read a number the way pilots say it, or return None if it makes no sense.

    "two seven zero" and "two seventy" are 270, "one two thousand five hundred" is 12500.
    """
    total, digits, tens_open = 0, "", False
    hundreds: int | None = None

    def value() -> int | None:
        part = int(digits) if digits else 0
        return part if hundreds is None else hundreds + part

    if not text.split():
        return None
    for word in text.split():
        if word in DIGITS:
            number = DIGITS[word]
            # "thirty five" is 35, but "thirty zero" is not a number.
            digits = digits[:-1] + str(number) if tens_open and number else digits + str(number)
            tens_open = False
        elif word in TEENS or word in TENS:
            digits += str(TEENS.get(word) or TENS[word])
            tens_open = word in TENS
        elif word in ("hundred", "thousand"):
            if not digits and (word == "hundred" or hundreds is None):
                return None
            if word == "hundred":
                if hundreds is not None:
                    return None
                hundreds = int(digits) * 100
            else:
                if total:
                    return None
                total, hundreds = value() * 1000, None
            digits, tens_open = "", False
        else:
            return None
    return total + (value() or 0)


def spoken_digits(text: str) -> str | None:
    """Read digits one after the other, such as "seven zero five" or "seventy five"."""
    result, tens_open = "", False
    for word in text.split():
        if word in DIGITS:
            digit = str(DIGITS[word])
            result = result[:-1] + digit if tens_open and digit != "0" else result + digit
            tens_open = False
        elif word in TEENS or word in TENS:
            result += str(TEENS.get(word) or TENS[word])
            tens_open = word in TENS
        else:
            return None
    return result or None


# --- Notation -----------------------------------------------------------------


def _parse(text: str) -> list:
    """Turn the notation into a tree of ("word"|"slot", text) and ("one"|"maybe", options)."""
    tokens = re.findall(r"{\w+}|[\[\]()|]|[^\s\[\]()|{}]+", text)

    def options(close: str | None) -> list:
        found: list = [[]]
        while tokens:
            token = tokens.pop(0)
            if token == close:
                return found
            if token == "|":
                found.append([])
            elif token == "[":
                found[-1].append(("maybe", options("]")))
            elif token == "(":
                found[-1].append(("one", options(")")))
            elif token.startswith("{"):
                found[-1].append(("slot", token[1:-1]))
            else:
                found[-1].append(("word", token))
        return found

    return options(None)[0]


def _pattern(tree: list) -> str:
    """Return a regular expression; every word is followed by one space."""
    result = ""
    for kind, value in tree:
        if kind == "word":
            result += re.escape(value) + " "
        elif kind == "slot":
            result += rf"(?P<{value}>(?:[\w'-]+ )+?)"
        else:
            inner = "|".join(_pattern(option) for option in value)
            result += f"(?:{inner})" + ("?" if kind == "maybe" else "")
    return result


def _srgs(tree: list) -> str:
    result = ""
    for kind, value in tree:
        if kind == "word":
            result += escape(value) + " "
        elif kind == "slot":
            result += f'<ruleref uri="#{value}"/>'
        else:
            inner = "".join(f"<item>{_srgs(option)}</item>" for option in value)
            repeat = ' repeat="0-1"' if kind == "maybe" else ""
            result += f"<item{repeat}><one-of>{inner}</one-of></item>"
    return result


PATTERNS = [
    (intent, re.compile(_pattern(_parse(f"[{NAME}] {phrase} [please]"))))
    for intent, phrases in PHRASES.items()
    for phrase in phrases
]
_NAMED = re.compile(_pattern(_parse(NAME)))


def plain(text: str) -> str:
    """Reduce a title to the words that can be spoken."""
    return " ".join(re.findall(r"[a-z']+|\d+", text.lower().replace("-", " ")))


def understand(text: str) -> Heard | None:
    """Return the meaning of recognised words, or None."""
    words = text.lower().strip() + " "
    for intent, pattern in PATTERNS:
        match = pattern.fullmatch(words)
        if not match:
            continue
        found, number = match.groupdict(), None
        if "number" in found:
            number = spoken_number(found["number"])
            if number is None:
                continue
            if "fraction" in found:
                digits = spoken_digits(found["fraction"])
                if digits is None or len(digits) > 3:
                    continue
                number = number * 1000 + int(digits.ljust(3, "0"))  # kHz
        name = found.get("list")
        return Heard(intent, number, name and name.strip(), bool(_NAMED.match(words)))
    return None


def grammar(lists: Iterable[str], language: str) -> str:
    """Return the SRGS grammar for the speech engine.

    Args:
        lists: Names of checklists.
        language: Such as ``en-US``.
    """
    items = "".join(
        f"<item>{_srgs(_parse(phrase))}</item>"
        for phrases in PHRASES.values()
        for phrase in phrases
    )
    names = sorted({plain(name) for name in lists} - {""}) or ["landing"]
    numbers = "".join(f"<item>{word}</item>" for word in NUMBER_WORDS)
    digits = "".join(f"<item>{word}</item>" for word in [*DIGITS, *TENS])
    choices = "".join(f"<item>{escape(name)}</item>" for name in names)
    name = _srgs(_parse(f"[{NAME}]"))
    return (
        f'<?xml version="1.0" encoding="utf-8"?>\n<grammar version="1.0" xml:lang="{language}"'
        ' root="command" xmlns="http://www.w3.org/2001/06/grammar">'
        f'<rule id="command" scope="public">{name}<one-of>{items}</one-of>'
        '<item repeat="0-1">please</item></rule>'
        f'<rule id="number"><item repeat="1-{MAX_NUMBER_WORDS}"><one-of>{numbers}</one-of></item>'
        f'</rule><rule id="list"><one-of>{choices}</one-of></rule>'
        f'<rule id="fraction"><item repeat="1-3"><one-of>{digits}</one-of></item></rule>'
        "</grammar>\n"
    )
