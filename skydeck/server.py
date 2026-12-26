"""Runs the web server on one port, or on two when HTTPS is on."""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import socket
import ssl
import sys
import threading
from collections.abc import Iterator

import uvicorn
from fastapi import FastAPI


class DualServer(uvicorn.Server):
    """Serves the same application over HTTP and, on a second port, HTTPS.

    HTTP stays on, because a phone needs it to download the certificate that
    makes HTTPS work. Two separate servers would start the application twice.
    """

    def __init__(self, config: uvicorn.Config, port: int, context: ssl.SSLContext) -> None:
        """Create the server.

        Args:
            config: Settings of the HTTP server.
            port: Port for HTTPS.
            context: TLS settings with the certificate.
        """
        super().__init__(config)
        self._secure = (port, context)

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        """Start listening on both ports."""
        await super().startup(sockets)
        port, context = self._secure
        loop = asyncio.get_running_loop()
        server = await loop.create_server(
            lambda: self.config.http_protocol_class(
                config=self.config, server_state=self.server_state, app_state=self.lifespan.state
            ),
            host=self.config.host,
            port=port,
            ssl=context,
            backlog=self.config.backlog,
        )
        self.servers.append(server)  # Closed together with the first one.


CTRL_CLOSE_EVENT = 2
CLOSE_WAIT_S = 4.5  # Windows ends the program after 5.


@contextlib.contextmanager
def stop_when_window_closes(server: uvicorn.Server) -> Iterator[None]:
    """Shut down properly when the user closes the console window.

    Windows ends the program as soon as the handler returns, so it waits until the
    flight is saved.
    """
    if sys.platform != "win32":
        yield
        return
    finished = threading.Event()

    def handle(event: int) -> bool:
        if event != CTRL_CLOSE_EVENT:
            return False
        server.should_exit = True
        finished.wait(CLOSE_WAIT_S)
        return True

    # Windows calls this on a thread of its own.
    handler = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong)(handle)
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.SetConsoleCtrlHandler(handler, True)
    try:
        yield
    finally:
        finished.set()
        kernel32.SetConsoleCtrlHandler(handler, False)


def serve(
    app: FastAPI, host: str, port: int, secure: tuple[int, ssl.SSLContext] | None = None
) -> None:
    """Run until Ctrl+C.

    Args:
        app: The application.
        host: Address to listen on.
        port: Port for HTTP.
        secure: Port and TLS settings for HTTPS, if wanted.
    """
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_config=None,
        log_level="warning",
        proxy_headers=False,  # Otherwise a header could fake the client address.
        timeout_graceful_shutdown=2,
    )
    server = DualServer(config, *secure) if secure else uvicorn.Server(config)
    app.state.stop = lambda: setattr(server, "should_exit", True)  # For the restart of an update.
    # Ctrl+C ends in this exception after a clean shutdown.
    with contextlib.suppress(KeyboardInterrupt), stop_when_window_closes(server):
        server.run()
