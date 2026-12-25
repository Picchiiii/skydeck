"""Local network helpers: finding this PC's address and keeping strangers out."""

from __future__ import annotations

import contextlib
import ipaddress
import socket
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from skydeck.away import Away, is_away_address, refusal


def is_local_address(address: str) -> bool:
    """Whether an IP address belongs to this PC or a private network at home."""
    if is_away_address(address):
        return False
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_private and not ip.is_unspecified


def lan_addresses() -> list[str]:
    """Return this PC's private IPv4 addresses, the most likely one first."""
    found: list[str] = []
    # Connecting a UDP socket sends nothing; it only makes Windows choose the
    # network adapter it would use.
    with (
        contextlib.suppress(OSError),
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe,
    ):
        probe.connect(("10.255.255.255", 1))
        found.append(probe.getsockname()[0])
    with contextlib.suppress(OSError):
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    return [
        ip
        for ip in dict.fromkeys(found)
        if is_local_address(ip) and not ip.startswith(("127.", "169.254."))
    ]


def port_is_free(host: str, port: int) -> bool:
    """Whether the server can listen on this address."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


class LanOnlyMiddleware:
    """Rejects requests that do not come from the local network.

    Three checks, because a private address alone is not enough:

    * the client address must be private;
    * the ``Host`` header must be an IP address or this PC's name, which stops a
      website from reaching SkyDeck through DNS rebinding;
    * the ``Origin`` header, when present, must be SkyDeck itself, which stops a
      website open in a browser on the LAN from opening the WebSocket.

    Devices in the user's own Tailscale network are let in if the user has turned that
    on, and may only read. This is checked here, so that no endpoint can forget it.
    """

    def __init__(self, app: ASGIApp, away: Away | None = None) -> None:
        self._app = app
        self._away = away
        name = socket.gethostname().lower()
        self._names = {"localhost", name, f"{name}.local"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one connection."""
        if scope["type"] not in ("http", "websocket") or self._allowed(scope):
            await self._app(scope, receive, send)
        elif self._watches(scope):
            # The WebSocket only sends; whatever a client says is ignored.
            reading = scope["type"] == "websocket"
            reason = None if reading else refusal(scope["method"], scope["path"])
            if reason is None:
                await self._app(scope, receive, send)
            else:
                await JSONResponse({"detail": reason}, 403)(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            response = PlainTextResponse("SkyDeck only accepts local connections", 403)
            await response(scope, receive, send)

    @staticmethod
    def _hostname(scope: Scope) -> str | None:
        """Return the name in the Host header, or None if the request is suspicious."""
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        origin = headers.get("origin")
        try:
            if origin is not None and urlsplit(origin).netloc != host:
                return None
            return urlsplit(f"//{host}").hostname
        except ValueError:
            return None

    def _allowed(self, scope: Scope) -> bool:
        client, hostname = scope.get("client"), self._hostname(scope)
        if not client or not hostname or not is_local_address(client[0]):
            return False
        return hostname in self._names or is_local_address(hostname)

    def _watches(self, scope: Scope) -> bool:
        client, hostname = scope.get("client"), self._hostname(scope)
        if not self._away or not client or not hostname or not is_away_address(client[0]):
            return False
        return self._away.accepts((scope.get("server") or (None,))[0], hostname)
