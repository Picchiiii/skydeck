"""Backups of the logbook, the roster and the settings: made daily, restored on request."""

from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from skydeck.storage import Storage

log = logging.getLogger(__name__)

SUFFIX = ".skydeck"
DAILY, SAFETY = "skydeck-", "before-restore-"
KEEP = {DAILY: 10, SAFETY: 3}


class Backups:
    """The folder with automatic backups. Call every method on the storage thread."""

    def __init__(self, storage: Storage, folder: Path | None) -> None:
        """Use a folder, or None to keep no automatic backups."""
        self._storage = storage
        self.folder = folder

    def _files(self, prefix: str = "") -> list[Path]:
        if self.folder is None or not self.folder.is_dir():
            return []
        found = [p for p in self.folder.glob(f"{prefix}*{SUFFIX}") if p.is_file()]
        return sorted(found, key=lambda path: (path.stat().st_mtime, path.name), reverse=True)

    def list(self) -> list[dict[str, Any]]:
        """Return the automatic backups, newest first."""
        entries = []
        for path in self._files():
            info = path.stat()
            made = datetime.fromtimestamp(info.st_mtime, UTC).isoformat(timespec="seconds")
            entries.append(
                {
                    "name": path.name,
                    "made_at": made,
                    "size_bytes": info.st_size,
                    "before_restore": path.name.startswith(SAFETY),
                }
            )
        return entries

    def find(self, name: str) -> Path | None:
        """Return a backup by its name. Only names from ``list`` exist, never paths."""
        return next((path for path in self._files() if path.name == name), None)

    def _make(self, prefix: str, label: str) -> None:
        if self.folder is None:
            return
        self._storage.write_backup(self.folder / f"{prefix}{label}{SUFFIX}")
        for old in self._files(prefix)[KEEP[prefix] :]:
            old.unlink(missing_ok=True)

    def make_daily(self) -> None:
        """Make today's backup, unless it exists.

        An empty logbook is not backed up: after a lost database, that would
        push out the good copies one by one.
        """
        if self.folder is None or not self._storage.has_flights():
            return
        today = date.today().isoformat()
        if self.find(f"{DAILY}{today}{SUFFIX}"):
            return
        try:
            self._make(DAILY, today)
        except (OSError, sqlite3.Error) as error:
            log.warning("Could not make a backup in %s: %s", self.folder, error)

    def restore(self, source: Path) -> int:
        """Replace logbook, roster and settings; return the number of flights.

        The current state is kept as a backup first. Raises BackupError if the
        file is not usable, in which case nothing has changed.
        """
        content = self._storage.read_backup(source)
        self._make(SAFETY, datetime.now().strftime("%Y-%m-%d-%H%M%S"))
        return self._storage.replace_content(content)
