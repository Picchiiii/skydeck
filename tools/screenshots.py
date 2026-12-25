"""Takes the screenshots for the documentation from a simulated flight.

Usage: ``python tools/screenshots.py``. Needs Google Chrome or Microsoft Edge, Pillow and
internet for map images and weather. Writes ``docs/images/*.webp``.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import websockets
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from skydeck.app import mock_plan  # noqa: E402
from skydeck.flight.geo import Airports  # noqa: E402
from skydeck.flight.tracker import FlightTracker  # noqa: E402
from skydeck.network import port_is_free  # noqa: E402
from skydeck.sim.mock import STEP_S, MockFlight, Stage  # noqa: E402
from skydeck.sim.telemetry import build_telemetry  # noqa: E402
from skydeck.storage import Storage  # noqa: E402

IMAGES = ROOT / "docs/images"
BROWSERS = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)
PHONE, LAPTOP = (390, 844, 2), (1440, 900, 1)
PIN = "2468"


def free_port() -> int:
    """Return a port that nothing uses."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Keep:
    """Holds the results of one flight, to store it several times."""

    def save_flight(self, flight: Any) -> None:
        """Remember the flight."""
        self.flight = flight

    def save_landing(self, _id: str, _airport: str | None, landing: Any) -> None:
        """Remember the landing."""
        self.landing = landing

    def save_recording(self, _id: str, columns: Any) -> None:
        """Remember the recording."""
        self.columns = columns


def fill_logbook(folder: Path) -> None:
    """Store a few flights, so that the logbook has something to show."""
    keep = Keep()
    tracker = FlightTracker(Airports(), keep, lambda *_: None, mock_plan())
    flight, step = MockFlight(), 0
    while not (flight.stage is Stage.SHUTDOWN and flight.stage_time > 10):
        flight.step(STEP_S)
        step += 1
        if step % 2 == 0:
            tracker.update(build_telemetry(flight.raw()), 2 * STEP_S)
    storage = Storage(folder / "skydeck-mock.sqlite3")
    # The first one matches its recording; the others only fill the lists.
    flown = (
        ("SDK", "SDK101", "LSZH", "LSGG", 142, 27, 128),
        ("IGO", "IGO2045", "VIDP", "VABB", 95, 118, 640),
        ("AIC", "AIC805", "VABB", "VIDP", 310, 121, 655),
        ("IGO", "IGO6012", "VOBL", "VIDP", 220, 158, 940),
        ("IGO", "IGO6451", "VIDP", "VOBL", 165, 155, 935),
        ("AIC", "AIC2927", "VABB", "VOMM", 260, 104, 560),
    )
    for i, values in reversed(list(enumerate(flown))):  # The oldest one first.
        airline, callsign, departure, arrival, fpm, minutes, miles = values
        entry = replace(
            keep.flight,
            id=f"demo{i}",
            airline=airline,
            callsign=callsign,
            departure=departure,
            arrival=arrival,
            started_at=(datetime.now(UTC) - timedelta(days=i + 1)).isoformat(timespec="seconds"),
            air_s=minutes * 60,
            block_s=minutes * 60 + 900,
            distance_nm=miles,
            max_alt_ft=18_000 if i == 0 else 36_000,
        )
        storage.save_flight(entry)
        if i == 0:
            storage.save_recording(entry.id, keep.columns)
        storage.save_landing(entry.id, arrival, replace(keep.landing, fpm=fpm))
    storage.close()


def call(port: int, method: str, path: str, body: Any = None) -> Any:
    """Send a request to SkyDeck."""
    request = urllib.request.Request(
        f"http://localhost:{port}/api/{path}",
        json.dumps(body).encode() if body is not None else None,
        {"Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=20) as answer:
        return json.load(answer)


class Page:
    """One browser tab, driven through the DevTools protocol."""

    def __init__(self, socket_url: str) -> None:
        self._url = socket_url
        self._id = 0

    async def open(self, url: str, size: tuple[int, int, int]) -> Page:
        """Load SkyDeck in a window of the given width, height and pixel density."""
        width, height, density = size
        self._socket = await websockets.connect(self._url, max_size=None)
        await self.send(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=height,
            deviceScaleFactor=density,
            mobile=size == PHONE,
        )
        await self.send("Emulation.setFocusEmulationEnabled", enabled=True)
        # The code for a phone would cover the page.
        hide = "HTMLDialogElement.prototype.showModal = () => {}"
        await self.send("Page.addScriptToEvaluateOnNewDocument", source=hide)
        await self.send("Page.navigate", url=url)
        await asyncio.sleep(3)
        return self

    async def send(self, method: str, **params: Any) -> dict[str, Any]:
        """Run a protocol command."""
        self._id += 1
        await self._socket.send(json.dumps({"id": self._id, "method": method, "params": params}))
        while True:
            message = json.loads(await self._socket.recv())
            if message.get("id") == self._id:
                return message.get("result", {})

    async def run(self, script: str, wait_s: float = 1.5) -> None:
        """Run a script in the page and wait for it to settle."""
        result = await self.send(
            "Runtime.evaluate", expression=script, awaitPromise=True, userGesture=True
        )
        if "exceptionDetails" in result:
            raise RuntimeError(f"{script}: {result['exceptionDetails']}")
        await asyncio.sleep(wait_s)

    async def view(self, name: str, wait_s: float = 2.0) -> None:
        """Open one of the views."""
        await self.run(f"document.querySelector('[data-open={name}]').click()", wait_s)

    async def shoot(self, name: str) -> None:
        """Save what is visible. WebP keeps the colours, which have meanings, and stays small."""
        # A focus ring would only distract.
        await self.run("document.activeElement?.blur()", 0.1)
        data = (await self.send("Page.captureScreenshot", format="png"))["data"]
        image = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
        target = IMAGES / f"{name}.webp"
        image.save(target, quality=88, method=6)
        print(f"  {target.name}: {image.width}x{image.height}, {target.stat().st_size // 1024} KB")


async def take(cruise: int, approach: int, debug: int) -> None:
    """Take all pictures."""

    async def page(port: int, size: tuple[int, int, int]) -> Page:
        request = urllib.request.Request(
            f"http://127.0.0.1:{debug}/json/new?about:blank", method="PUT"
        )
        with await asyncio.to_thread(urllib.request.urlopen, request) as answer:
            target = json.load(answer)["webSocketDebuggerUrl"]
        return await Page(target).open(f"http://localhost:{port}/", size)

    async def laptop() -> None:
        tab = await page(cruise, LAPTOP)
        await tab.view("briefing", 6)
        await tab.shoot("briefing-laptop")
        await tab.view("logbook")
        await tab.shoot("logbook-laptop")
        await tab.run("document.querySelector('#flights button').click()", 4)
        await tab.run("(s=>{s.value=s.max*.8;s.dispatchEvent(new Event('input'))})(scrub)", 4)
        await tab.shoot("replay-laptop")
        await tab.view("settings")
        await tab.shoot("settings-laptop")
        await tab.view("flight")
        for _ in range(60):  # The fuel figures need some time to settle.
            if (await asyncio.to_thread(call, cruise, "GET", "copilot"))["burn_kgh"]:
                break
            await asyncio.sleep(1)
        await tab.run("0")
        await tab.shoot("flight-laptop")

    async def phone() -> None:
        tab = await page(cruise, PHONE)
        await tab.view("map", 5)
        await tab.shoot("map-phone")
        await tab.view("roster")
        await tab.shoot("roster-phone")
        await tab.view("checklist")
        await tab.shoot("checklist-phone")

    async def landing() -> None:
        tab = await page(approach, PHONE)
        await tab.shoot("flight-phone")
        await tab.view("controls")
        form = "document.getElementById('unlock-form')"
        await tab.run(f"{form}.pin.value='{PIN}';{form}.requestSubmit()")
        await tab.shoot("controls-phone")
        await tab.view("flight")
        # The page keeps the card hidden until the aircraft has touched down.
        await tab.run(
            """new Promise((done) => {
              const card = document.getElementById("landing-card");
              const timer = setInterval(() => {
                if (!card.hidden) { clearInterval(timer); done(); }
              }, 300);
              setTimeout(done, 70000);
            })"""
        )
        await tab.shoot("landing-phone")

    await asyncio.gather(laptop(), phone(), landing())


def main() -> None:
    """Start SkyDeck and a browser, and take the pictures."""
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if not browser:
        sys.exit("Google Chrome or Microsoft Edge is needed.")
    IMAGES.mkdir(exist_ok=True)
    # The usual port looks right in the picture of the settings.
    cruise = 8420 if port_is_free("0.0.0.0", 8420) else free_port()
    approach, debug = free_port(), free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder = Path(name)
        (folder / "a").mkdir()
        fill_logbook(folder / "a")

        def skydeck(port: int, data: str, *options: str) -> subprocess.Popen:
            # An example address, so that no real one gets into the pictures.
            command = [sys.executable, "-m", "skydeck", "--mock", "--no-qr", "--lan-ip"]
            command += ["192.168.1.20", "--host", "127.0.0.1", "--port", str(port)]
            return subprocess.Popen(
                [*command, "--data-dir", str(folder / data), *options],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        processes = [
            skydeck(cruise, "a", "--mock-start", "cruise"),
            skydeck(approach, "b", "--mock-start", "approach", "--mock-speed", "4"),
            subprocess.Popen(
                [
                    browser,
                    "--headless=new",
                    f"--remote-debugging-port={debug}",
                    f"--user-data-dir={folder / 'browser'}",
                    "--no-first-run",
                    "--lang=en-GB",
                    "about:blank",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ),
        ]
        try:
            for port in (cruise, approach):
                for _ in range(60):
                    try:
                        call(port, "GET", "telemetry")
                        break
                    except OSError:
                        time.sleep(0.3)
            today = date.today()
            for days, callsign, origin, destination, airline, aircraft in (
                (0, "IGO2045", "VIDP", "VABB", "IGO", "A20N"),
                (0, "IGO6012", "VABB", "VOBL", "IGO", "A20N"),
                (1, "AIC111", "VIDP", "EGLL", "AIC", "B789"),
            ):
                duty = {
                    "date": (today + timedelta(days=days)).isoformat(),
                    "callsign": callsign,
                    "origin": origin,
                    "destination": destination,
                    "virtual_airline": airline,
                    "aircraft": aircraft,
                }
                call(cruise, "POST", "roster", duty)
            call(approach, "PUT", "controls/pin", {"pin": PIN})
            asyncio.run(take(cruise, approach, debug))
        finally:
            for process in processes:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True
                )


if __name__ == "__main__":
    os.environ["PYTHONUTF8"] = "1"
    main()
