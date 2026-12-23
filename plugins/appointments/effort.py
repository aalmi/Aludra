"""How much one calendar may cost: a file from outside must not use up the time of the others."""

from __future__ import annotations

import time

READING_S = 12.0
# All calendars together have to be done well before the service ends the run (30 s, with the
# start of Python). A slow one gets what the others leave.
RUN_S = 24.0


class TooMuchError(RuntimeError):
    """The calendar takes too long or holds too much. No ValueError: it ends the whole reading."""


class Effort:
    """The time one calendar has. Whoever goes through something long asks it at every step."""

    def __init__(self, seconds: float = READING_S) -> None:
        """Start the time now."""
        self._ends = time.monotonic() + seconds

    def check(self) -> None:
        """Raise TooMuchError once the time is over."""
        if time.monotonic() > self._ends:
            raise TooMuchError("the calendar takes too long to read")
