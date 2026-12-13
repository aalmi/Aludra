"""Counts the requests for place names of the current day.

The count has to survive a restart: a frame that restarts (or restarts in a loop) must not
begin its day anew. Writing it down with every request would open the write-protected
system up to 300 times a day. So the file is written ahead instead: it holds the number up
to which requests are granted, a block further than the last one that went out. A
restart, also after a power cut, continues at the number in the file: it may have asked up
to a block less than it believes, never more. The limit of the day therefore holds
strictly, with a handful of writes a day. Stopping the service writes the true number.

A day begins only when the clock moves forward to it. When it is set back a little (a
correction by the time server, a change of time zone), the count of the later day goes on:
otherwise the day that comes again would begin anew and the limit could be had twice. A
clock set back by more than MAX_BACK_DAYS was wrong before (or is now). The count begins anew.
"""

from __future__ import annotations

import datetime
import json
import threading
import time
from pathlib import Path

from .. import files, journal
from ..write_window import WriteWindow

BLOCK = 50
MAX_BACK_DAYS = 2


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _is_new_day(counted: str, today: str) -> bool:
    """Tell whether `today` begins a new count after the day `counted` (both YYYY-MM-DD)."""
    try:
        back = datetime.date.fromisoformat(counted) - datetime.date.fromisoformat(today)
    except ValueError:
        return counted != today  # no day was counted yet (or the file holds none)
    return back.days < 0 or back.days > MAX_BACK_DAYS


class DailyCount:
    """How many requests went out today, and whether one more is within the limit."""

    def __init__(self, store: Path, window: WriteWindow, limit: int) -> None:
        """Create the counter. The file is read on first use."""
        self._store = store
        self._window = window
        self._limit = limit
        self._lock = threading.Lock()
        self._day = ""
        self._count = 0
        self._granted = 0  # the number in the file, the count never passes it unwritten
        self._loaded = False

    def _current(self) -> int:
        """Return the count of today (0 on a new day). Called under the lock."""
        if not self._loaded:
            stored = files.read_json_object(self._store)
            count = stored.get("count")
            self._day = str(stored.get("day", ""))
            if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                self._count = self._granted = count
            self._loaded = True
        today = _today()
        if _is_new_day(self._day, today):
            self._day, self._count, self._granted = today, 0, 0
        return self._count

    def used_up(self) -> bool:
        """Tell whether the requests of today are used up."""
        with self._lock:
            return self._current() >= self._limit

    def add(self) -> None:
        """Count one request (also one that failed: it reached the source or tried to)."""
        with self._lock:
            self._count = self._current() + 1
            if self._count == self._limit:
                journal.log(f"place names: the {self._limit} requests of today are used up")
            if self._count > self._granted:
                self._write(min(self._limit, self._count + BLOCK - 1))

    def save(self) -> None:
        """Write the true count (the service stops): what was granted and not used is kept."""
        with self._lock:
            if self._loaded and self._current() != self._granted:
                self._write(self._count)

    def _write(self, granted: int) -> None:
        try:
            with self._window:
                self._store.parent.mkdir(parents=True, exist_ok=True)
                content = json.dumps({"day": self._day, "count": granted})
                files.write_atomic(self._store, content)
        except OSError as error:
            journal.note("store count of place requests", error)  # tried again with the next
            return
        self._granted = granted
