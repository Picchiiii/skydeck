"""Interactive checklists that follow the flight.

A checklist file holds all lists of one aircraft type. The state lives on the
PC, so every device shows the same ticks.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from skydeck.flight.phases import Phase
from skydeck.flight.tracker import FlightTracker
from skydeck.sim.simvars import DATA_DIR
from skydeck.sim.telemetry import Telemetry

log = logging.getLogger(__name__)

BUILT_IN = DATA_DIR / "checklists"
TELEMETRY_FIELDS = {f.name for f in fields(Telemetry)}


class Stage(StrEnum):
    """Parts of a flight that lists belong to, in order."""

    BEFORE_START = "before_start"
    TAXI_OUT = "taxi_out"
    TAKEOFF = "takeoff"
    CLIMB = "climb"
    CRUISE = "cruise"
    DESCENT = "descent"
    APPROACH = "approach"
    TAXI_IN = "taxi_in"
    SHUTDOWN = "shutdown"


STAGES = list(Stage)


class Range(BaseModel):
    """Limits for a number, both included."""

    model_config = ConfigDict(extra="forbid")

    min: float = float("-inf")
    max: float = float("inf")


def _known_fields(names: Any) -> None:
    unknown = set(names) - TELEMETRY_FIELDS
    if unknown:
        raise ValueError(f"unknown telemetry field {', '.join(sorted(unknown))}")


class Item(BaseModel):
    """One line of a list."""

    model_config = ConfigDict(extra="forbid")

    item: str = Field(min_length=1, max_length=80)
    action: str = Field(max_length=120)
    # Replaces the action when the plan has all values named in it.
    plan: str = Field("", max_length=120)
    auto: dict[str, bool | Range] = {}

    @field_validator("auto")
    @classmethod
    def _check_auto(cls, auto: dict[str, bool | Range]) -> dict[str, bool | Range]:
        _known_fields(auto)
        return auto

    @field_validator("plan")
    @classmethod
    def _check_plan(cls, plan: str) -> str:
        unknown = set(re.findall(r"{(.*?)}", plan)) - PLAN_VALUES
        if unknown:
            raise ValueError(f"unknown plan value {', '.join(sorted(unknown))}")
        return plan


# "fuel" is a text in the chosen unit. The flex temperature is always in °C, because
# that is what the aircraft's computer takes.
PLAN_VALUES = {"v1", "vr", "v2", "flaps", "flex_c", "fuel", "fuel_kg", "cruise_ft"}


class CheckList(BaseModel):
    """One list, such as "Before takeoff"."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=40)
    when: Stage
    items: list[Item] = Field(min_length=1, max_length=60)


class ChecklistFile(BaseModel):
    """All lists for one aircraft type."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    match: str  # regular expression searched in the aircraft title
    priority: int = 0
    # Telemetry fields not to trust, by regular expression for the title.
    unreliable: dict[str, list[str]] = {}
    lists: list[CheckList] = Field(min_length=1, max_length=40)

    @field_validator("match")
    @classmethod
    def _check_match(cls, match: str) -> str:
        return _valid_expression(match)

    @field_validator("unreliable")
    @classmethod
    def _check_unreliable(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        for expression, names in value.items():
            _valid_expression(expression)
            _known_fields(names)
        return value


def _valid_expression(expression: str) -> str:
    try:
        re.compile(expression)
    except re.error as error:
        raise ValueError(f"not a valid regular expression: {error}") from error
    return expression


@dataclass(frozen=True)
class Library:
    """All checklist files, by id. The id is the file name without ``.json``."""

    files: dict[str, ChecklistFile] = field(default_factory=dict)
    errors: tuple[str, ...] = ()

    def find(self, title: str, choice: str | None = None) -> str | None:
        """Return the id for an aircraft; the user's choice comes first."""
        if choice in self.files:
            return choice
        matching = [
            key for key, file in self.files.items() if re.search(file.match, title, re.IGNORECASE)
        ]
        return max(matching, key=lambda key: self.files[key].priority, default=None)


def load_library(own: Path | None = None) -> Library:
    """Read the built-in files and the user's own.

    An own file replaces the built-in one with the same name. A broken own
    file is reported, and the built-in one stays in use.

    Args:
        own: Folder with the user's files; it does not have to exist.
    """
    files: dict[str, ChecklistFile] = {}
    errors = []
    for folder in (BUILT_IN, own):
        # The user's files come first in ``files``, so they win equal priorities.
        found = {}
        for path in sorted(folder.glob("*.json")) if folder else []:
            try:
                # Notepad may save a byte order mark, which "utf-8-sig" skips.
                content = json.loads(path.read_text(encoding="utf-8-sig"))
                found[path.stem] = ChecklistFile.model_validate(content)
            except ValidationError as error:
                first = error.errors()[0]
                where = ".".join(map(str, first["loc"]))
                errors.append(f"{path.name}: {where}: {first['msg']}")
            except (ValueError, OSError) as error:
                errors.append(f"{path.name}: {error}")
        files = {**found, **{k: v for k, v in files.items() if k not in found}}
    for error in errors:
        log.warning("Checklist file ignored: %s", error)
    return Library(files, tuple(errors))


def _matches(value: Any, wanted: bool | Range) -> bool:
    if value is None:
        return False
    if isinstance(wanted, bool):
        return bool(value) is wanted
    return wanted.min <= value <= wanted.max


class ChecklistRunner:
    """Keeps the ticks and opens the right list for each part of the flight."""

    def __init__(
        self,
        tracker: FlightTracker,
        library: Library,
        emit: Callable[[str, dict[str, Any]], None],
    ) -> None:
        """Create the runner.

        Args:
            tracker: Gives the phase, the plan and the settings.
            library: Checklist files.
            emit: Sends a message to all browsers.
        """
        self._tracker = tracker
        self._library = library
        self._emit = emit
        self._flight: tuple[int, str] | None = None
        self._title = ""
        self._id: str | None = None
        self._sent: tuple[Any, ...] | None = None
        self._restart()

    def _restart(self) -> None:
        self._stage: Stage | None = None
        self._landed = False
        self._current = 0
        self._ticked: set[tuple[int, int]] = set()  # by hand
        self._seen: set[tuple[int, int]] = set()  # by the simulator

    @property
    def id(self) -> str | None:
        """Id of the checklist file in use."""
        return self._id

    @property
    def _lists(self) -> list[CheckList]:
        return self._library.files[self._id].lists if self._id else []

    @property
    def current(self) -> int:
        """Number of the open list."""
        return self._current

    def all_titles(self) -> set[str]:
        """Return the names of the lists of every aircraft."""
        return {part.title for file in self._library.files.values() for part in file.lists}

    # --- Input ------------------------------------------------------------------

    def update(self, t: Telemetry) -> None:
        """Follow the flight. Call after the tracker has processed the sample."""
        phase = self._tracker.phase
        if phase is None or not t.aircraft:
            return
        flight = (self._tracker.session, t.aircraft)
        if flight != self._flight:
            self._flight, self._title = flight, t.aircraft
            self._restart()
        self._choose_file()
        self._enter(self._stage_of(phase))
        self._look(t)
        self._send()

    def set_library(self, library: Library) -> None:
        """Use newly read files. Ticks are kept if nothing changed."""
        if library != self._library:
            before = self._lists
            self._library = library
            self._choose_file()
            if self._lists != before:
                self._restart()
        self._send()

    def settings_changed(self) -> None:
        """Apply another choice of checklist at once."""
        self._choose_file()
        self._send()

    def tick(self, number: int, item: int, done: bool) -> None:
        """Tick or clear an item.

        Raises:
            IndexError: If there is no such item.
        """
        if not (0 <= number < len(self._lists) and 0 <= item < len(self._lists[number].items)):
            raise IndexError("No such item")
        was_complete = self._complete(number)
        if done:
            self._ticked.add((number, item))
        else:
            self._ticked.discard((number, item))
            self._seen.discard((number, item))
        if number == self._current and not was_complete:
            self._advance()
        self._send()

    def open(self, number: int) -> None:
        """Show another list. It stays open until the flight moves on.

        Raises:
            IndexError: If there is no such list.
        """
        if not 0 <= number < len(self._lists):
            raise IndexError("No such list")
        self._current = number
        self._send()

    def start_over(self) -> None:
        """Clear all ticks, for the next flight."""
        self._restart()
        if self._tracker.phase:
            self._enter(self._stage_of(self._tracker.phase))
        self._send()

    # --- Following the flight -----------------------------------------------------

    def _choose_file(self) -> None:
        if not self._title:
            return
        choice = self._tracker.settings.checklists.get(self._title)
        found = self._library.find(self._title, choice)
        if found != self._id:
            self._id = found
            self._restart()

    def _stage_of(self, phase: Phase) -> Stage:
        if phase is Phase.LANDED:
            self._landed = True
            return Stage.APPROACH  # Hands off the tablet until the runway is vacated.
        if phase is Phase.PARKED:
            return Stage.SHUTDOWN if self._landed else Stage.BEFORE_START
        if phase is Phase.TAXI:
            if self._stage is Stage.SHUTDOWN:
                self._restart()  # Parked, and now leaving again.
            return Stage.TAXI_IN if self._landed else Stage.TAXI_OUT
        self._landed = False
        return Stage(phase.value)

    def _enter(self, stage: Stage) -> None:
        before, self._stage = self._stage, stage
        if stage is before:
            return
        if stage is Stage.CLIMB and before in (Stage.TAKEOFF, Stage.APPROACH):
            # After a go-around or touch-and-go, these lists are needed again.
            again = STAGES.index(Stage.CLIMB)
            for marks in (self._ticked, self._seen):
                marks -= {
                    m for m in marks if STAGES.index(self._lists[m[0]].when) >= again
                }  # fmt: skip
        self._open_next(0)

    def _open_next(self, start: int) -> None:
        """Open the first unfinished list of this stage; stay if there is none."""
        for number in range(start, len(self._lists)):
            if self._lists[number].when is self._stage and not self._complete(number):
                self._current = number
                return

    def _advance(self) -> None:
        if self._complete(self._current):
            self._open_next(self._current + 1)

    def watches(self, number: int, item: int) -> bool:
        """Whether the simulator shows when an item is done."""
        auto = self._lists[number].items[item].auto
        distrusted = {
            name
            for expression, names in self._library.files[self._id].unreliable.items()
            if re.search(expression, self._title, re.IGNORECASE)
            for name in names
        }
        return bool(auto) and not distrusted & auto.keys()

    def _look(self, t: Telemetry) -> None:
        """Tick what the simulator shows as done, in the open list only."""
        number = self._current
        if not self._lists or self._complete(number):
            return  # Finished lists stay as they are when switches move later.
        for index, item in enumerate(self._lists[number].items):
            if not self.watches(number, index):
                continue
            if all(_matches(getattr(t, name), want) for name, want in item.auto.items()):
                self._seen.add((number, index))
            else:
                self._seen.discard((number, index))
        self._advance()

    # --- Output -------------------------------------------------------------------

    def _done(self, number: int, item: int) -> bool:
        return (number, item) in self._ticked or (number, item) in self._seen

    def _complete(self, number: int) -> bool:
        return all(self._done(number, i) for i in range(len(self._lists[number].items)))

    def snapshot(self) -> dict[str, Any]:
        """Return the message for browsers."""
        values = self._tracker.plan_values()

        def action(item: Item) -> str:
            needed = re.findall(r"{(.*?)}", item.plan)
            if item.plan and all(values.get(name) not in (None, "") for name in needed):
                return re.sub(r"{(.*?)}", lambda m: _show(values[m[1]]), item.plan)
            return item.action

        return {
            "id": self._id,
            "name": self._library.files[self._id].name if self._id else None,
            "aircraft": self._title or None,
            "current": self._current if self._id else None,
            "lists": [
                {
                    "title": part.title,
                    "when": part.when.value,
                    "complete": self._complete(number),
                    "items": [
                        {
                            "item": item.item,
                            "action": action(item),
                            "done": self._done(number, i),
                            "auto": (number, i) in self._seen,
                        }
                        for i, item in enumerate(part.items)
                    ],
                }
                for number, part in enumerate(self._lists)
            ],
            "available": [
                {"id": key, "name": file.name}
                for key, file in sorted(self._library.files.items(), key=lambda f: f[1].name)
            ],
            "errors": list(self._library.errors),
        }

    def _send(self) -> None:
        key = (
            self._id, self._title, self._current, frozenset(self._ticked),
            frozenset(self._seen), self._tracker.plan_values(), id(self._library),
        )  # fmt: skip
        if key != self._sent:
            self._sent = key
            self._emit("checklist", self.snapshot())


def _show(value: Any) -> str:
    return f"{value:,.0f}" if isinstance(value, (int, float)) else str(value)
