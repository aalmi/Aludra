"""What plugins keep across restarts: one small JSON object per plugin on the data area.

The data of a plugin lives in memory and is fetched anew after a restart. What cannot be
fetched again (a course of prices written along) a data part hands over as `keep`. It gets
it back as `kept` with every request. The data area lies on the write-protected system, so
the values are held in memory and written together, seldom: once an hour if something
changed, and when the service is stopped. A power cut costs at most that hour.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from .. import files, journal
from ..write_window import WriteWindow

FLUSH_S = 3600.0
LIMIT_BYTES = 64_000
FILE_MODE = 0o600  # what a plugin keeps may stem from its secrets
SUFFIX = ".json"
UNUSABLE = ""  # stands for a file that is there but holds nothing usable


def encoded(value: dict[str, Any]) -> str:
    """Return the text a value is stored as. Equal values give equal texts."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class KeptStore:
    """The kept values of all plugins, in memory and on disk. Safe to use from any thread."""

    def __init__(self, directory: Path, window: WriteWindow, flush_s: float = FLUSH_S) -> None:
        """Create the store. A value is read from its file when first asked for."""
        self._directory = directory
        self._window = window
        self._flush_s = flush_s
        self._lock = threading.Lock()  # the values in memory
        # One writer at a time. Not the lock above: opening the write-protected system can
        # take seconds, and meanwhile every plugin still gets and puts its value.
        self._writing = threading.Lock()
        self._values: dict[str, dict[str, Any] | None] = {}
        self._written: dict[str, str | None] = {}  # what the file holds, None: no file

    def _file(self, identifier: str) -> Path:
        return self._directory / f"{identifier}{SUFFIX}"

    def _load(self, identifier: str) -> None:
        """Read the file of a plugin once. An unreadable or oversized one counts as nothing."""
        if identifier in self._values:
            return
        path = self._file(identifier)
        value: dict[str, Any] | None = None
        exists = True
        try:
            if path.stat().st_size <= LIMIT_BYTES:
                value = files.read_json_object(path) or None
        except OSError as error:
            journal.note(f"kept values of plugin {identifier}", error, missing_ok=True)
            exists = False
        self._values[identifier] = value
        # An unusable file is not "nothing kept": the next flush removes it.
        self._written[identifier] = encoded(value) if value else (UNUSABLE if exists else None)

    def get(self, identifier: str) -> dict[str, Any] | None:
        """Return what the plugin kept, or None."""
        with self._lock:
            self._load(identifier)
            return self._values[identifier]

    def put(self, identifier: str, value: dict[str, Any] | None) -> None:
        """Remember the value (None: nothing). It reaches the disk with the next `flush`."""
        with self._lock:
            self._load(identifier)
            self._values[identifier] = value or None

    def _pending(self) -> dict[str, str | None]:
        """Return what differs from the files: plugin -> text to write, None to remove."""
        pending: dict[str, str | None] = {}
        for identifier, value in self._values.items():
            text = encoded(value) if value else None
            if text != self._written.get(identifier):
                pending[identifier] = text
        return pending

    def flush(self, only: str | None = None) -> None:
        """Write everything that changed, in one opening of the write-protected system.

        `only`: write what changed for this plugin alone. The others wait for their time.
        """
        with self._writing:
            with self._lock:
                pending = self._pending()
            if only is not None:
                pending = {name: text for name, text in pending.items() if name == only}
            if not pending:
                return
            try:
                with self._window:
                    self._directory.mkdir(parents=True, exist_ok=True)
                    for identifier, text in pending.items():
                        self._store(identifier, text)
            except OSError as error:
                journal.note("kept values of plugins", error)  # tried again at the next flush

    def _store(self, identifier: str, text: str | None) -> None:
        if text is None:
            self._file(identifier).unlink(missing_ok=True)
            files.sync_directory(self._directory)  # else the file may come back after a power cut
        else:
            files.write_atomic(self._file(identifier), text, FILE_MODE)
        with self._lock:
            self._written[identifier] = text

    def forget(self, identifier: str) -> None:
        """Drop the value of a plugin at once, in memory and on disk (it was switched off).

        Only this plugin is written, and only if it kept something: a plugin that is switched
        off is looked at again and again, and must not write the others' values early each time.
        """
        self.put(identifier, None)
        self.flush(only=identifier)

    def tidy(self, known: set[str]) -> None:
        """Remove the files of plugins that no longer exist on this device."""
        try:
            stale = [path for path in self._directory.glob(f"*{SUFFIX}") if path.stem not in known]
        except OSError as error:
            journal.note("kept values of plugins", error)
            return
        if not stale:
            return
        with self._window:
            for path in stale:
                files.remove(path)
            files.sync_directory(self._directory)

    def run(self) -> None:
        """Write what changed once per period, forever (background work)."""
        while True:
            time.sleep(self._flush_s)
            self.flush()
