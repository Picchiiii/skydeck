"""Requests to the few internet services SkyDeck uses."""

from __future__ import annotations

import asyncio
import hashlib
import http.client
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

TIMEOUT_S = 20
MAX_BYTES = 20_000_000


class OnlineError(Exception):
    """A request failed. The message can be shown to the user."""


def _fetch(url: str, service: str) -> tuple[int, bytes]:
    # No-cache: an answer a proxy kept could hide a new plan or a new version.
    request = urllib.request.Request(
        url, headers={"User-Agent": "SkyDeck", "Cache-Control": "no-cache"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return response.status, response.read(MAX_BYTES)
    except urllib.error.HTTPError as error:
        return error.code, error.read(MAX_BYTES)
    except (OSError, http.client.HTTPException) as error:
        log.info("%s request failed: %s", service, error)
        raise OnlineError(f"Can't reach {service}. Check your internet connection.") from error


async def get_json(url: str, params: dict[str, str], service: str) -> tuple[int, Any]:
    """Fetch JSON without blocking the event loop.

    Args:
        url: HTTPS address without a query.
        params: Query parameters.
        service: Name used in error messages.

    Returns:
        HTTP status and content; the content is None for an empty answer.

    Raises:
        OnlineError: If the service cannot be reached or does not answer in JSON.
    """
    address = f"{url}?{urllib.parse.urlencode(params)}" if params else url
    status, body = await asyncio.to_thread(_fetch, address, service)
    if not body.strip():
        return status, None
    try:
        return status, json.loads(body)
    except ValueError as error:
        raise OnlineError(
            f"{service} is not working properly right now. Try again later."
        ) from error


CHUNK_BYTES = 256 * 1024


def download(
    url: str, target: Path, max_bytes: int, progress: Callable[[int], None] | None = None
) -> str:
    """Save a file, without loading it into memory. Blocks; run it on a worker thread.

    Args:
        url: Address of the file.
        target: Where to write it. Left behind half-written if the download fails.
        max_bytes: The download stops with an error beyond this size.
        progress: Called with the number of bytes received so far.

    Returns:
        SHA-256 of the received bytes, in lower-case hexadecimal.

    Raises:
        OnlineError: If the file cannot be fetched or is too large.
    """
    request = urllib.request.Request(
        url, headers={"User-Agent": "SkyDeck", "Cache-Control": "no-cache"}
    )
    digest, received = hashlib.sha256(), 0
    try:
        with (
            urllib.request.urlopen(request, timeout=TIMEOUT_S) as response,
            target.open("wb") as file,
        ):
            while chunk := response.read(CHUNK_BYTES):
                received += len(chunk)
                if received > max_bytes:
                    raise OnlineError("The download is larger than expected.")
                digest.update(chunk)
                file.write(chunk)
                if progress:
                    progress(received)
    except (OSError, http.client.HTTPException) as error:
        log.info("Download of %s failed: %s", url, error)
        raise OnlineError("The download stopped. Check your internet connection.") from error
    return digest.hexdigest()
