"""PIN protection for the simulator controls."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import secrets
import time
from collections.abc import Callable

SESSION_S = 12 * 3600
FREE_TRIES = 5
FIRST_LOCK_S = 30.0
LONGEST_LOCK_S = 900.0
SALT_BYTES = 16


class AccessError(Exception):
    """The PIN was refused. The message can be shown to the user."""

    def __init__(self, message: str, wait_s: int = 0) -> None:
        super().__init__(message)
        self.wait_s = wait_s


def is_this_pc(address: str) -> bool:
    """Whether a client address belongs to a browser on this PC."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    mapped = ip.ipv4_mapped if isinstance(ip, ipaddress.IPv6Address) else None
    return (mapped or ip).is_loopback


def _hash(pin: str, salt: bytes) -> bytes:
    # Slow on purpose: a stolen database does not give the PIN away at once.
    return hashlib.scrypt(pin.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_pin(pin: str) -> str:
    """Return the text to store for a PIN."""
    salt = secrets.token_bytes(SALT_BYTES)
    return (salt + _hash(pin, salt)).hex()


def _matches(pin: str, stored: str) -> bool:
    data = bytes.fromhex(stored)
    salt, expected = data[:SALT_BYTES], data[SALT_BYTES:]
    return hmac.compare_digest(_hash(pin, salt), expected)


class Access:
    """Checks the PIN and remembers which browsers entered it.

    Sessions live in memory only, so restarting SkyDeck locks every device.
    """

    def __init__(
        self,
        stored: str | None,
        save: Callable[[str | None], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the check.

        Args:
            stored: Result of ``hash_pin``, or None while no PIN is set.
            save: Stores a new hash.
            clock: Replaced in tests.
        """
        self._stored = stored
        self._save = save
        self._clock = clock
        self._sessions: dict[str, float] = {}  # token to end of validity
        self._failures = 0
        self._locked_until = 0.0
        # One try at a time, or parallel guesses would slip past the lock.
        self._one_try = asyncio.Lock()

    @property
    def pin_set(self) -> bool:
        """Whether a PIN exists. Without one, nothing can be controlled."""
        return self._stored is not None

    @property
    def wait_s(self) -> int:
        """Seconds until the next try is allowed."""
        return max(0, round(self._locked_until - self._clock() + 0.5))

    async def change_pin(self, pin: str | None) -> None:
        """Set or remove the PIN, and lock every device."""
        self._stored = await asyncio.to_thread(hash_pin, pin) if pin else None
        self._sessions.clear()
        self._failures, self._locked_until = 0, 0.0
        self._save(self._stored)

    async def unlock(self, pin: str) -> str:
        """Check a PIN.

        Returns:
            Token for the browser's cookie.

        Raises:
            AccessError: If the PIN is wrong, or too many wrong ones were entered.
        """
        async with self._one_try:
            if not self._stored:
                raise AccessError("No PIN is set yet.")
            if self._clock() < self._locked_until:
                raise AccessError(f"Too many wrong PINs. Wait {self.wait_s} seconds.", self.wait_s)
            stored = self._stored
            matches = await asyncio.to_thread(_matches, pin, stored)
            if stored != self._stored:
                raise AccessError("The PIN has just been changed. Try again.")
            if not matches:
                self._failures += 1
                extra = self._failures - FREE_TRIES
                if extra >= 0:
                    # The lock counts for all devices, because an address is easy to change.
                    lock = min(LONGEST_LOCK_S, FIRST_LOCK_S * 2 ** min(extra, 10))
                    self._locked_until = self._clock() + lock
                raise AccessError("Wrong PIN.", self.wait_s if extra >= 0 else 0)
            self._failures = 0
            now = self._clock()
            self._sessions = {t: end for t, end in self._sessions.items() if end > now}
            token = secrets.token_urlsafe(32)
            self._sessions[token] = now + SESSION_S
            return token

    def allows(self, token: str | None) -> bool:
        """Whether a browser has entered the PIN."""
        return bool(token) and self._sessions.get(token, 0.0) > self._clock()

    def lock(self, token: str | None) -> None:
        """Forget one browser."""
        self._sessions.pop(token or "", None)
