"""Runs the speech engines of Windows in a process of their own.

They need .NET, which Windows PowerShell brings along, so no package has to be
installed. If the engine crashes, SkyDeck keeps running.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from skydeck.sim.simvars import DATA_DIR

log = logging.getLogger(__name__)

SCRIPT = DATA_DIR / "voice" / "listener.ps1"
STOP_S = 1.5

LineCallback = Callable[[dict[str, Any]], None]


class Engine(Protocol):
    """What the co-pilot needs from a speech engine."""

    def say(self, text: str) -> None:
        """Speak after what is already waiting."""

    def stop(self) -> None:
        """Stop listening and speaking."""


def powershell() -> Path:
    """Return the path of Windows PowerShell."""
    root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    return root / "System32/WindowsPowerShell/v1.0/powershell.exe"


class WindowsEngine:
    """One listening session. Lines arrive on a thread of its own."""

    def __init__(self, grammar: str, language: str, on_line: LineCallback, wave: str = "") -> None:
        """Start listening.

        Args:
            grammar: SRGS grammar.
            language: Such as ``en-US``.
            on_line: Receives each message of ``listener.ps1``, and ``{"error": "stopped"}``
                if the engine ends by itself.
            wave: Sound file to use instead of the microphone, for tests.
        """
        self._on_line = on_line
        self._ended = False
        self._folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        path = Path(self._folder.name) / "grammar.xml"
        path.write_text(grammar, encoding="utf-8")
        command = [str(powershell()), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass"]
        command += ["-File", str(SCRIPT), "-Grammar", str(path), "-Language", language]
        if wave:
            command += ["-Wave", wave]
        self._process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        threading.Thread(target=self._read, name="Voice", daemon=True).start()

    def _read(self) -> None:
        failed = False
        for line in self._process.stdout or ():
            try:
                message = json.loads(line)
            except ValueError:
                log.debug("Voice engine: %s", line.strip())
                continue
            failed = failed or "error" in message
            self._on_line(message)
        if not self._ended and not failed:
            self._on_line({"error": "stopped"})

    def say(self, text: str) -> None:
        """Speak after what is already waiting."""
        try:
            self._process.stdin.write(json.dumps({"say": text}) + "\n")
            self._process.stdin.flush()
        except OSError:
            log.debug("The voice engine is gone")

    def stop(self) -> None:
        """Stop listening and speaking."""
        self._ended = True
        try:
            self._process.stdin.close()  # Asks the script to end.
        except OSError:
            log.debug("The voice engine was already gone")
        try:
            self._process.wait(STOP_S)
        except subprocess.TimeoutExpired:
            self._process.kill()
        self._folder.cleanup()


def start_engine(grammar: str, language: str, on_line: LineCallback) -> Engine:
    """Start listening to the microphone.

    Raises:
        OSError: If this computer cannot do it.
    """
    if sys.platform != "win32" or not powershell().exists():
        raise OSError("The voice co-pilot needs Windows.")
    return WindowsEngine(grammar, language, on_line)
