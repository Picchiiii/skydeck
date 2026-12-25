"""One other device at a time: it scans a code from the PC's screen to connect."""

from __future__ import annotations

import hmac
import re
import secrets
import time
from collections.abc import Callable
from http.cookies import CookieError, SimpleCookie
from typing import Any

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from skydeck.access import is_this_pc

COOKIE = "skydeck_device"
# Without letters and digits that look alike. Eight of them give 10^12 codes, too many
# to guess over a network before the next start.
LETTERS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
LENGTH = 8
SCAN = "Scan the code on your PC to connect this device."
# What a device needs to find the PC and to connect. Everything else waits for the code.
OPEN_PATHS = ("/api/version", "/api/pair")
DEVICES = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android device"))
COMPUTERS = (("Windows", "Windows PC"), ("Macintosh", "Mac"), ("Linux", "Linux PC"))


def device_name(user_agent: str) -> str:
    """Return a plain name for a browser's device."""
    for mark, name in (*DEVICES, *COMPUTERS):
        if mark in user_agent:
            return name
    return "Another device"


def pair_link(address: str, key: str) -> str:
    """Return what the QR code holds. The part after # never reaches a server log."""
    return f"{address}/pair.html#{key}"


class Pairing:
    """Knows the current code and the one device that used one.

    Everything lives in memory only, so closing SkyDeck ends the connection for good.
    """

    def __init__(self) -> None:
        """Start without a device and with a fresh code."""
        self.on_change: Callable[[], None] = lambda: None
        self.session = secrets.token_hex(8)  # Tells the PC's page that SkyDeck was restarted.
        self.key = self._new_key()
        self._token: str | None = None
        self._name = ""
        self._since = 0.0

    @staticmethod
    def _new_key() -> str:
        return "".join(secrets.choice(LETTERS) for _ in range(LENGTH))

    @property
    def shown_key(self) -> str:
        """The code as people read and type it."""
        return f"{self.key[:4]}-{self.key[4:]}"

    def claim(self, key: str, name: str) -> str | None:
        """Connect a device in place of the one before.

        Returns:
            Token for the device's cookie, or None if the code is wrong or used.
        """
        typed = re.sub(r"[\s-]", "", key).upper()
        if not hmac.compare_digest(typed.encode(), self.key.encode()):
            return None
        self.key = self._new_key()
        self._token, self._name, self._since = secrets.token_urlsafe(32), name, time.time()
        self.on_change()
        return self._token

    def disconnect(self) -> None:
        """Cut the device off. Its code was used, so it needs the new one."""
        self._token = None
        self.on_change()

    def allows(self, token: str | None) -> bool:
        """Whether a cookie belongs to the connected device."""
        if not token or not self._token:
            return False
        return hmac.compare_digest(token.encode(), self._token.encode())

    def snapshot(self) -> dict[str, Any] | None:
        """Return the connected device, or None."""
        return {"name": self._name, "since": round(self._since)} if self._token else None

    def admits(self, scope: Scope) -> bool:
        """Whether a connection comes from this PC or from the connected device."""
        client = scope.get("client")
        if client and is_this_pc(client[0]):
            return True
        cookies: SimpleCookie = SimpleCookie()
        try:
            cookies.load(Headers(scope=scope).get("cookie", ""))
        except CookieError:
            return False
        return COOKIE in cookies and self.allows(cookies[COOKIE].value)


class OneDeviceMiddleware:
    """Keeps every device but the connected one away from data and controls.

    The page itself is open to the local network; it holds nothing private and has to
    load before a code can be entered.
    """

    def __init__(self, app: ASGIApp, pairing: Pairing) -> None:
        self._app = app
        self._pairing = pairing

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one connection."""
        kind, path = scope["type"], scope.get("path", "")
        closed = kind == "websocket" or (
            kind == "http" and path.startswith("/api") and path not in OPEN_PATHS
        )
        if not closed or self._pairing.admits(scope):
            await self._app(scope, receive, send)
        elif kind == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            await JSONResponse({"detail": SCAN}, 401)(scope, receive, send)
