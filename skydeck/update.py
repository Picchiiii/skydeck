"""Updates of SkyDeck.exe: check the website, download, verify and restart into the new version.

Each release puts ``update.json`` on the website, written by ``website/publish.py``. The Android
app reads the same file by itself. See docs/adr/0016-updates.md.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skydeck import online

log = logging.getLogger(__name__)

UPDATE_URL = "https://skydeck-copilot.vercel.app/update.json"
START_DELAY_S = 3  # Lets the start-up finish first.
CHECK_EVERY_S = 24 * 3600  # For a SkyDeck that stays open for days.
BUSY_WAIT_S = 30  # How often to look whether the flight is over.
MAX_EXE_BYTES = 200_000_000
MAX_NOTES = 2000
RESTART_TRIES = 60  # About a minute for the old SkyDeck to close.

_VERSION = re.compile(r"(\d{1,4})\.(\d{1,4})\.(\d{1,4})")
_SHA256 = re.compile(r"[0-9a-f]{64}")
# Only names that SkyDeck gives its own downloads, so no other file is ever deleted.
_DOWNLOAD = re.compile(r"SkyDeck-\d{1,4}\.\d{1,4}\.\d{1,4}\.exe(\.part)?", re.IGNORECASE)

GetJson = Callable[[str, dict[str, str], str], Awaitable[tuple[int, Any]]]
Download = Callable[[str, Path, int, Callable[[int], None] | None], str]


DAMAGED = "The download was damaged, so SkyDeck deleted it. Try again later."


class UpdateError(Exception):
    """An update cannot go on. The message can be shown to the user."""


def parse_version(text: object) -> tuple[int, int, int] | None:
    """Return a version such as ``1.7.0`` as numbers, or None if it is not one."""
    if not isinstance(text, str) or not (match := _VERSION.fullmatch(text.strip())):
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def is_newer(published: object, installed: str) -> bool:
    """Whether the published version is newer. Anything unreadable is never newer."""
    new, old = parse_version(published), parse_version(installed)
    return new is not None and old is not None and new > old


def same_site(url: str, source: str) -> bool:
    """Whether a file lies on the same site as the update file, so nobody else can offer one."""
    file, origin = urllib.parse.urlsplit(url), urllib.parse.urlsplit(source)
    return (
        file.scheme in ("https", "http")
        and (file.scheme, file.netloc.lower()) == (origin.scheme, origin.netloc.lower())
        and not file.username
        and not file.password
    )


@dataclass(frozen=True)
class Release:
    """The newest SkyDeck.exe on the website."""

    version: str
    notes: str
    url: str
    size: int
    sha256: str


def parse_release(data: object, source: str) -> Release | None:
    """Read the Windows part of ``update.json``.

    Args:
        data: The decoded JSON.
        source: Address it came from; the file must be on the same site.

    Returns:
        The release, or None if anything is missing or looks wrong.
    """
    if not isinstance(data, dict) or not isinstance(windows := data.get("windows"), dict):
        return None
    version, notes = data.get("version"), data.get("notes", "")
    url, size, sha256 = windows.get("url"), windows.get("size"), windows.get("sha256")
    if (
        parse_version(version) is None
        or not isinstance(notes, str)
        or not isinstance(url, str)
        or not same_site(url, source)
        or not isinstance(size, int)
        or isinstance(size, bool)
        or not 0 < size <= MAX_EXE_BYTES
        or not isinstance(sha256, str)
        or not _SHA256.fullmatch(sha256.lower())
    ):
        return None
    return Release(str(version).strip(), notes.strip()[:MAX_NOTES], url, size, sha256.lower())


def file_sha256(path: Path) -> str:
    """Return the SHA-256 of a file in lower-case hexadecimal."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def verify(path: Path, release: Release) -> None:
    """Check size and checksum of a download.

    Raises:
        UpdateError: If the file is not the published one.
    """
    if path.stat().st_size != release.size or file_sha256(path) != release.sha256:
        raise UpdateError(DAMAGED)


def _quote(text: str) -> str:
    # A batch file expands %, even inside quotes.
    return text.replace("%", "%%")


def restart_script(new: Path, exe: Path, args: list[str]) -> str:
    """Return a batch file that puts the new .exe in place and starts it.

    Windows does not let anybody replace a running .exe, so the script tries until SkyDeck
    has closed. If that never happens, it starts the old one again.
    """
    command = _quote(subprocess.list2cmdline(args))
    return (
        "@echo off\r\n"
        "rem Written by SkyDeck: puts the new version in place once the old one has closed.\r\n"
        "set tries=0\r\n"
        ":again\r\n"
        "ping -n 2 127.0.0.1 >nul\r\n"
        f'move /y "{_quote(str(new))}" "{_quote(str(exe))}" >nul 2>&1 && goto start\r\n'
        "set /a tries+=1\r\n"
        f"if %tries% lss {RESTART_TRIES} goto again\r\n"
        ":start\r\n"
        f'start "" "{_quote(str(exe))}" {command}\r\n'
        'del "%~f0"\r\n'
    )


def restart_args(argv: list[str]) -> list[str]:
    """Options for the new start. The open page reconnects, so no second browser tab."""
    args = list(argv)
    if not any(a in ("--open", "--no-open") for a in args):
        args.append("--no-open")
    return args


def leftovers(folders: list[Path], running: Path | None) -> list[Path]:
    """Return old downloads of SkyDeck in its download folders, never the running .exe."""
    keep = running.resolve() if running else None
    found = []
    for folder in folders:
        try:
            files = list(folder.iterdir())
        except OSError:
            continue  # Missing or not readable: nothing of SkyDeck's in it.
        for path in files:
            if _DOWNLOAD.fullmatch(path.name) and path.is_file() and path.resolve() != keep:
                found.append(path)
    return found


def fresh_environment() -> dict[str, str]:
    """Return the environment for the new SkyDeck.exe.

    The .exe passes its own variables to its children. A new .exe that found them would take
    itself for the inner part of the old one and stop at once.
    """
    keep = {k: v for k, v in os.environ.items() if not k.upper().startswith(("_PYI", "_MEI"))}
    return {**keep, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


class Updater:
    """Knows the newest release and the state of its download."""

    def __init__(
        self,
        url: str | None,
        installed: str,
        folders: list[Path],
        wanted: Callable[[], bool],
        *,
        exe: Path | None = None,
        fetch: GetJson | None = None,
        download: Download | None = None,
        found: Callable[[], None] | None = None,
        busy: Callable[[], bool] | None = None,
    ) -> None:
        """Create the updater.

        Args:
            url: Address of ``update.json``, or None to never check.
            installed: Version that is running.
            folders: Where to save a download, the first that can be written.
            wanted: Returns whether automatic updates are on.
            exe: The running SkyDeck.exe, or None when SkyDeck runs from source.
            fetch: Replaced in tests.
            download: Replaced in tests.
            found: Called when the automatic check finds a new version.
            busy: Returns whether a flight is on, which the offer must not interrupt.
        """
        self.url = url
        self.installed = installed
        self.folders = folders
        self.exe = exe
        self._wanted = wanted
        self._fetch = fetch or online.get_json
        self._download = download or online.download
        self._found = found
        self._busy = busy or (lambda: False)
        self.announced: str | None = None  # version offered by itself in this session
        self.dismissed: str | None = None  # version the user said Later to
        self.latest: Release | None = None
        self.checked = False
        self.error: str | None = None
        self.state = "idle"  # idle, downloading, ready or failed
        self.received = 0
        self.download_error: str | None = None
        self.path: Path | None = None

    @property
    def newer(self) -> bool:
        """Whether the newest release is newer than this one."""
        return self.latest is not None and is_newer(self.latest.version, self.installed)

    async def run(self) -> None:
        """Tidy up, then check after the start and once a day, if automatic updates are on."""
        await asyncio.sleep(START_DELAY_S)
        await asyncio.to_thread(self.clean)
        while True:
            await self.tick()
            await asyncio.sleep(CHECK_EVERY_S)

    async def tick(self) -> None:
        """One automatic check, with an offer once the flight is over."""
        if not self._wanted():
            return
        await self.check()
        if not self.newer or self._found is None or self.latest is None:
            return
        version = self.latest.version
        if version in (self.announced, self.dismissed):
            return  # Each version is offered by itself only once in a session.
        while self._busy():
            await asyncio.sleep(BUSY_WAIT_S)
        self.announced = version
        self._found()

    def later(self) -> None:
        """Do not offer the newest version again until SkyDeck starts anew."""
        if self.latest is not None:
            self.dismissed = self.latest.version

    def clean(self) -> list[Path]:
        """Delete old downloads, which a restart or a failed swap left behind.

        Returns:
            The deleted files.
        """
        deleted = []
        for path in leftovers(self.folders, self.exe):
            try:
                path.unlink()
                deleted.append(path)
            except OSError as error:  # In use, such as a copy started by hand.
                log.info("Could not delete %s: %s", path.name, error)
        if deleted:
            log.info("Deleted old downloads: %s", ", ".join(p.name for p in deleted))
        return deleted

    async def check(self) -> None:
        """Ask the website for the newest version. Never raises: failures are only noted."""
        if self.url is None:
            self.error = "Updates are off in this copy of SkyDeck."
            return
        try:
            status, data = await self._fetch(self.url, {}, "the SkyDeck website")
        except online.OnlineError as error:
            self.error = str(error)
            return
        release = parse_release(data, self.url) if status == 200 else None
        if release is None:
            log.info("No usable update information (status %s)", status)
            self.error = "The SkyDeck website has no update information right now."
            return
        if self.latest != release:
            self._forget_download()
        self.latest, self.checked, self.error = release, True, None
        log.info("Newest SkyDeck: %s, this one: %s", release.version, self.installed)

    def _forget_download(self) -> None:
        if self.state != "downloading":
            self.state, self.received, self.path, self.download_error = "idle", 0, None, None

    async def download(self) -> None:
        """Download and verify the newest release. A failed download only changes the state.

        Raises:
            UpdateError: If there is nothing newer to download.
        """
        release = self.latest
        if release is None or not self.newer:
            raise UpdateError("You have the latest version.")
        if self.state in ("downloading", "ready"):
            return
        self.state, self.received, self.download_error = "downloading", 0, None
        try:
            self.path = await asyncio.to_thread(self._fetch_file, release)
            self.state = "ready"
            log.info("SkyDeck %s downloaded and verified: %s", release.version, self.path)
        except (UpdateError, online.OnlineError) as error:
            self.state, self.download_error = "failed", str(error)
            log.info("Update not downloaded: %s", error)

    def _fetch_file(self, release: Release) -> Path:
        name = f"SkyDeck-{release.version}.exe"
        for folder in self.folders:
            part = folder / f"{name}.part"
            try:
                folder.mkdir(parents=True, exist_ok=True)
                part.unlink(missing_ok=True)
                part.touch()
            except OSError:
                continue  # Not writable, such as Program Files.
            try:
                digest = self._download(release.url, part, release.size, self._progress)
                if digest != release.sha256:
                    raise UpdateError(DAMAGED)
                verify(part, release)  # Again from the disk, which is what will run.
                return part.replace(folder / name)
            except OSError as error:
                part.unlink(missing_ok=True)
                raise UpdateError("Could not save the download. Is the disk full?") from error
            except (UpdateError, online.OnlineError):
                part.unlink(missing_ok=True)
                raise
        raise UpdateError("Could not save the download: no folder can be written.")

    def _progress(self, received: int) -> None:
        self.received = received

    def restart(self, argv: list[str], stop: Callable[[], None]) -> None:
        """Close SkyDeck and start the downloaded version in place of this one.

        Raises:
            UpdateError: If there is no verified download or SkyDeck runs from source.
        """
        if self.exe is None:
            raise UpdateError("SkyDeck runs from source here. Start the downloaded file yourself.")
        if self.state != "ready" or self.path is None or self.latest is None:
            raise UpdateError("Download the new version first.")
        try:
            verify(self.path, self.latest)  # It could have changed on the disk meanwhile.
        except (OSError, UpdateError) as error:
            self.state, self.path = "failed", None
            raise UpdateError("The download is gone or damaged. Download it again.") from error
        script = Path(tempfile.gettempdir()) / f"skydeck-update-{os.getpid()}.bat"
        script.write_text(restart_script(self.path, self.exe, restart_args(argv)), "ascii")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        subprocess.Popen(
            ["cmd", "/c", str(script)], creationflags=flags, close_fds=True, env=fresh_environment()
        )
        log.info("Restarting into SkyDeck %s", self.latest.version)
        stop()

    def open_folder(self) -> None:
        """Show the downloaded file in Explorer.

        Raises:
            UpdateError: If there is no download.
        """
        if self.state != "ready" or self.path is None or not self.path.is_file():
            raise UpdateError("Download the new version first.")
        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{self.path}"])

    def snapshot(self, here: bool) -> dict[str, Any]:
        """Return the state for the settings page.

        Args:
            here: Whether the browser runs on this PC; only it may download.
        """
        latest = self.latest
        return {
            "installed": self.installed,
            "auto": self._wanted(),
            "checked": self.checked,
            "error": self.error,
            "newer": self.newer,
            "latest": None
            if latest is None
            else {"version": latest.version, "notes": latest.notes, "size": latest.size},
            "download": {
                "state": self.state,
                "received": self.received,
                "error": self.download_error,
            },
            "dismissed": latest is not None and latest.version == self.dismissed,
            "in_flight": self._busy(),
            "can_download": here,
            "can_restart": here and self.exe is not None,
        }
