"""Watching from away: which devices of the user's own Tailscale network may look in.

Tailscale is a private, encrypted network between the user's devices. SkyDeck only asks
it for the address of this PC. See docs/adr/0014-away-through-tailscale.md.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

NETWORKS = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
CHECK_EVERY_S = 60
WATCH_ONLY = "Away from home you can only watch. Change this on your home Wi-Fi."
# A backup holds the settings too, and nobody needs one on the road.
HOME_ONLY = ("/api/backup", "/api/backups", "/api/docs", "/api/openapi.json")


def is_away_address(address: str) -> bool:
    """Whether an address belongs to a Tailscale network."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip in network for network in NETWORKS if network.version == ip.version)


def _program() -> str | None:
    usual = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Tailscale/tailscale.exe"
    return shutil.which("tailscale") or (str(usual) if usual.is_file() else None)


def find_address() -> tuple[bool, str | None]:
    """Ask Tailscale for the IPv4 address of this PC.

    Returns:
        Whether Tailscale is installed, and the address if it is connected.
    """
    program = _program()
    if program is None:
        return False, None
    try:
        answer = subprocess.run(
            [program, "ip", "-4"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as error:
        log.info("Tailscale does not answer: %s", error)
        return True, None
    address = answer.stdout.strip().splitlines()[0] if answer.stdout.strip() else ""
    good = answer.returncode == 0 and is_away_address(address)
    return True, address if good else None


class Away:
    """Knows whether watching from away is on, and this PC's address for it."""

    def __init__(self, wanted: Callable[[], bool]) -> None:
        """Create the gate, closed until ``refresh`` has found an address.

        Args:
            wanted: Returns whether the user has turned it on.
        """
        self._wanted = wanted
        self.installed = False
        self.address: str | None = None

    async def refresh(self) -> None:
        """Look for the address again."""
        self.installed, address = await asyncio.to_thread(find_address)
        if address != self.address:
            log.info("Away from home: %s", "ready" if address else "Tailscale is not connected")
        self.address = address

    async def run(self) -> None:
        """Keep the address up to date while it is needed."""
        while True:
            if self._wanted():
                await self.refresh()
            await asyncio.sleep(CHECK_EVERY_S)

    @property
    def open(self) -> bool:
        """Whether devices may connect from away."""
        return self._wanted() and self.address is not None

    def accepts(self, arrived_at: str | None, hostname: str) -> bool:
        """Whether a Tailscale client may connect at all.

        The connection has to arrive at this PC's Tailscale address. Some internet
        providers use the same address range, so the client's address proves nothing.
        """
        return self.open and arrived_at == self.address and hostname == self.address

    def snapshot(self, port: int) -> dict[str, Any]:
        """Return the state for the settings page and the app."""
        url = f"http://{self.address}:{port}" if self.open else None
        return {"on": self._wanted(), "installed": self.installed, "url": url}


def refusal(method: str, path: str) -> str | None:
    """Return why a request from away is refused, or None if it only reads."""
    # Entering the code changes nothing but who may watch.
    if method not in ("GET", "HEAD") and (method, path) != ("POST", "/api/pair"):
        return WATCH_ONLY
    home_only = any(path == p or path.startswith(f"{p}/") for p in HOME_ONLY)
    return "This works only on your home Wi-Fi." if home_only else None
