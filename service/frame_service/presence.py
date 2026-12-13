"""What the display on the device shows right now, as it reports it (`POST /api/v2/display`).

Kept in memory only: which large view is open (plugins may be fetched more often while
theirs is, the live mode) and which photo is showing (for plugins that use
`current_photo`). A report is trusted for a limited time, so a display that crashed or forgot
to say that it closed a view cannot keep a plugin in live mode.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

# The display repeats its report every minute while a view is open.
REPORT_VALID_S = 150.0
# However long a view stays open, live mode ends this long after it was opened.
LIVE_MAX_S = 600.0


class Presence:
    """The last report of the display. Every method may be called from any thread."""

    def __init__(
        self, dark: Callable[[], bool], clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Create it without a report. `dark()` tells whether the screen rests."""
        self._dark = dark
        self._clock = clock
        self._lock = threading.Lock()
        self._detail: str | None = None
        self._opened = 0.0
        self._reported = 0.0
        self._photo: str | None = None
        # Told when the open view or the photo changed.
        self.changed: Callable[[], None] = lambda: None

    def note_detail(self, identifier: str | None) -> None:
        """Take the report which plugin's large view is open (None: none)."""
        now = self._clock()
        with self._lock:
            new = identifier != self._detail
            if new:
                self._detail, self._opened = identifier, now
            self._reported = now
        if new:
            self.changed()

    def note_photo(self, identifier: str | None) -> None:
        """Take the report which photo is showing (None: none)."""
        with self._lock:
            new = identifier != self._photo
            self._photo = identifier
        if new:
            self.changed()

    @property
    def photo(self) -> str | None:
        """Return the id of the photo the display shows, as far as it said.

        None while the screen rests: nothing is showing then, whatever was reported last.
        """
        with self._lock:
            shown = self._photo
        return None if self._dark() else shown

    def live_seconds_left(self, identifier: str) -> float:
        """Return how long the large view of a plugin still counts as open, 0 if it does not.

        Over when the display says so, when it has not repeated its report in time, a fixed
        time after the view was opened, and at once while the screen rests.
        """
        now = self._clock()
        with self._lock:
            if self._detail != identifier:
                return 0.0
            left = min(self._reported + REPORT_VALID_S, self._opened + LIVE_MAX_S) - now
        return 0.0 if left <= 0 or self._dark() else left
