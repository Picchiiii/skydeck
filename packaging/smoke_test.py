"""Checks a built SkyDeck.exe the way a PC without Python would run it.

Usage: ``python packaging/smoke_test.py [path to SkyDeck.exe]``. Takes about 20 seconds.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = re.search(r'__version__ = "(.+)"', (ROOT / "skydeck/__init__.py").read_text())[1]


def free_port() -> int:
    """Return a port that nothing uses."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def check(good: object, what: str) -> None:
    """Report one result and stop at the first failure."""
    print(f"  {'OK ' if good else '!! '} {what}")
    if not good:
        sys.exit(1)


def bare_environment(temp: Path) -> dict[str, str]:
    """Return an environment without Python, with its own folder for unpacked files."""
    keep = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "USERPROFILE", "LOCALAPPDATA")
    result = {k: v for k, v in os.environ.items() if k.upper() in keep}
    system = os.environ["SYSTEMROOT"]
    path = rf"{system}\System32;{system};{system}\System32\WindowsPowerShell\v1.0"
    return {**result, "PATH": path, "TEMP": str(temp), "TMP": str(temp)}


def flight(exe: Path, folder: Path, environment: dict[str, str]) -> None:
    """Start a simulated flight, read it over HTTP and HTTPS and stop with Ctrl+C."""
    port, secure = free_port(), free_port()
    options = ["--mock", "--mock-start", "cruise", "--no-open", "--https"]
    options += ["--port", str(port), "--https-port", str(secure), "--data-dir", str(folder / "d")]
    log = folder / "log.txt"
    started = time.monotonic()
    with log.open("wb") as output:
        process = subprocess.Popen(
            [exe, *options],
            stdout=output,
            stderr=subprocess.STDOUT,
            env=environment,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )

    def get(path: str) -> bytes:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as answer:
            return answer.read()

    try:
        while True:
            try:
                live = json.loads(get("/api/status"))["status"] == "live"
            except OSError:
                live = False
            if live or time.monotonic() - started > 40 or process.poll() is not None:
                break
            time.sleep(0.2)
        check(live, f"Simulated flight is live after {time.monotonic() - started:.1f} s")
        check(json.loads(get("/api/version"))["version"] == VERSION, f"Version is {VERSION}")
        web = ROOT / "skydeck/web"
        files = [p for p in web.rglob("*") if p.is_file()]
        same = all(get(f"/{p.relative_to(web).as_posix()}") == p.read_bytes() for p in files)
        check(same, f"All {len(files)} files of the page are served unchanged")
        check(json.loads(get("/api/airports?q=VIDP")), "Airports are found")
        check(json.loads(get("/api/checklist"))["lists"], "Checklists are found")
        check(json.loads(get("/api/copilot"))["phase"] == "cruise", "Co-pilot follows the flight")
        check(
            "--https" in json.loads(get("/api/connect"))["https_start"], "HTTPS hint fits the .exe"
        )
        trust = ssl.create_default_context(cafile=str(folder / "d/https/authority.crt"))
        url = f"https://localhost:{secure}/api/version"
        with urllib.request.urlopen(url, context=trust, timeout=5) as answer:
            check(answer.status == 200, "HTTPS works with the new certificate")
        process.send_signal(signal.CTRL_BREAK_EVENT)
        process.wait(15)
    finally:
        if process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    text = log.read_text(encoding="utf-8", errors="replace")
    check("Traceback" not in text and "ERROR" not in text, "Stops without errors in the log")


CLOSE_WINDOW = """
import ctypes, sys
kernel32, user32 = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
kernel32.GetConsoleWindow.restype = ctypes.c_void_p
kernel32.FreeConsole()
if kernel32.AttachConsole(int(sys.argv[1])):
    user32.PostMessageW(ctypes.c_void_p(kernel32.GetConsoleWindow()), 0x10, 0, 0)  # WM_CLOSE
"""


def closing_the_window(exe: Path, folder: Path, environment: dict[str, str]) -> None:
    """Close the window during a flight, which must not lose the flight."""
    port, data = free_port(), folder / "closed"
    hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
    options = ["--mock", "--mock-start", "cruise", "--no-open", "--port", str(port)]
    process = subprocess.Popen(
        [exe, *options, "--data-dir", str(data)],
        env=environment,
        startupinfo=hidden,
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
    try:
        url, until = f"http://127.0.0.1:{port}/api/copilot", time.monotonic() + 40
        flying = False
        while not flying and time.monotonic() < until:
            time.sleep(0.3)
            try:
                with urllib.request.urlopen(url, timeout=5) as answer:
                    flying = json.load(answer).get("phase") == "cruise"
            except OSError:
                pass
        check(flying, "Flies in a window of its own")
        # The helper is closed together with the window, so its exit code means nothing.
        subprocess.run([sys.executable, "-c", CLOSE_WINDOW, str(process.pid)], timeout=20)
        process.wait(15)
    finally:
        if process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    database = sqlite3.connect(data / "skydeck-mock.sqlite3")
    saved = database.execute("SELECT count(*) FROM flights").fetchone()[0]
    database.close()
    check(saved == 1, "Closing the window saves the flight")


def main() -> None:
    """Run all checks."""
    built = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist/SkyDeck.exe"
    print(f"\nChecking {built} ({built.stat().st_size / 1e6:.0f} MB)\n")
    # A space and an accent, because user names contain them.
    with tempfile.TemporaryDirectory(prefix="Sky Déck ") as name:
        folder = Path(name)
        temp = folder / "temp"
        temp.mkdir()
        exe = Path(shutil.copy(built, folder))
        environment = bare_environment(temp)

        def output(*options: str) -> str:
            return subprocess.run(
                [exe, *options],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                env=environment,
                stdin=subprocess.DEVNULL,
                timeout=60,
            ).stdout

        check(VERSION in output("--version"), "Prints its version")
        check("OK  SimConnect library loads" in output("--check"), "SimConnect library loads")
        licenses = output("--licenses")
        check(
            all(name in licenses for name in ("SimConnect", "GNU AFFERO", "Leaflet")),
            "Licenses are included",
        )
        flight(exe, folder, environment)
        closing_the_window(exe, folder, environment)
        check(not list(temp.iterdir()), "Leaves no unpacked files behind")
    print("\n  All good.\n")


if __name__ == "__main__":
    main()
