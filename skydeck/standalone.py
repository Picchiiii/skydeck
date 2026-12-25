"""What differs when SkyDeck runs as SkyDeck.exe instead of from its source folder."""

from __future__ import annotations

import ctypes
import sys
import traceback
from collections.abc import Callable
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

# How to start SkyDeck with HTTPS, shown on the settings page.
HTTPS_START = f"{Path(sys.executable).name} --https" if FROZEN else "start-https.bat"

LICENSES = Path(__file__).resolve().parent.parent / "licenses"  # exists only in the .exe


def owns_console() -> bool:
    """Whether the window closes together with SkyDeck, as after a double-click."""
    if sys.platform != "win32" or not sys.stdin or not sys.stdin.isatty():
        return False
    kernel32 = ctypes.WinDLL("kernel32")
    count = kernel32.GetConsoleProcessList((ctypes.c_ulong * 8)(), 8)
    return 0 < count <= 2  # SkyDeck and the part of the .exe that unpacks it.


def print_licenses() -> int:
    """Print the licenses of the packages inside the .exe."""
    files = sorted(LICENSES.glob("*.txt"))
    if not files:
        print("Run from source: every package has its license in .venv\\Lib\\site-packages.")
    for file in files:
        print(f"\n{'=' * 78}\n{file.stem}\n{'=' * 78}\n")
        print(file.read_text(encoding="utf-8"))
    return 0


def run(main: Callable[[], int]) -> int:
    """Run SkyDeck so that messages stay readable when its window is about to close.

    Returns:
        Process exit code.
    """
    hold = owns_console()
    if hold:
        ctypes.WinDLL("kernel32").SetConsoleTitleW("SkyDeck")
    try:
        code = main()
    except SystemExit as error:  # argparse, after --help or a wrong option
        code = error.code if isinstance(error.code, int) else 1
    except Exception:
        traceback.print_exc()
        code = 1
    if hold and (code or "--check" in sys.argv or "--help" in sys.argv):
        input("\nPress Enter to close this window.")
    return code
