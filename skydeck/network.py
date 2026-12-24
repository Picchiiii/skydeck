"""Local network helpers: finding this PC's address and keeping strangers out."""

from __future__ import annotations

import contextlib
import ipaddress
import socket
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send


def is_local_address(address: str) -> bool:
    """Whether an IP address belongs to this PC or a private network."""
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
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        name = socket.gethostname().lower()
        self._names = {"localhost", name, f"{name}.local"}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one connection."""
        if scope["type"] not in ("http", "websocket") or self._allowed(scope):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            response = PlainTextResponse("SkyDeck only accepts local connections", 403)
            await response(scope, receive, send)

    def _allowed(self, scope: Scope) -> bool:
        client = scope.get("client")
        if not client or not is_local_address(client[0]):
            return False
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        try:
            hostname = urlsplit(f"//{host}").hostname or ""
        except ValueError:
            return False
        if hostname not in self._names and not is_local_address(hostname):
            return False
        origin = headers.get("origin")
        return origin is None or urlsplit(origin).netloc == host
