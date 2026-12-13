"""A time the clock of the device has reached, kept on the data area (the clock stamp).

With an empty battery the hardware clock forgets the time and the device starts in the past:
certificates would not be valid yet (updates check them), and the
photos of the day would sort wrongly. systemd-timesyncd sets the clock at its start no earlier
than the modification time of its file /var/lib/systemd/timesync/clock, but /var is memory on
the device and the file is gone after every restart. So the service keeps such a time on the
data area: an empty file whose modification time is the time. It is written once the network
has set the clock, and then once a day while it does, never from a clock set by hand.
`aludra-restore-clock` hands it to timesyncd before timesyncd starts (its drop-in).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from .. import files, journal
from ..write_window import WriteWindow

SAVE_EVERY_S = 24 * 3600
LOOK_EVERY_S = 60
FILE_MODE = 0o644


class ClockStamp:
    """Keeps the time the network gave the clock on the data area, seldom."""

    def __init__(
        self,
        path: Path,
        window: WriteWindow,
        synchronised: Callable[[], bool],
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Create the stamp at `path`. `synchronised` tells whether the network set the clock."""
        self._path = path
        self._window = window
        self._synchronised = synchronised
        self._sleep = sleep

    def save(self) -> bool:
        """Write the stamp with the time of now. False (noted) if that failed."""
        try:
            with self._window:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                files.write_atomic(self._path, b"", FILE_MODE)
        except OSError as error:
            journal.note("clock stamp", error)
            return False
        return True

    def step(self) -> float:
        """Save the stamp if the network has set the clock. Return the seconds until the next step.

        A stamp that could not be written is tried again at the next look.
        """
        if not self._synchronised() or not self.save():
            return LOOK_EVERY_S
        return SAVE_EVERY_S

    def watch(self) -> None:
        """Keep the stamp for as long as the service runs (background work)."""
        while True:
            self._sleep(self.step())
