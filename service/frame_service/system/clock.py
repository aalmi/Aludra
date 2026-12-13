"""The clock of the device: whether the network sets it, and setting it by hand."""

from __future__ import annotations

import re
import time
from pathlib import Path

from .. import journal
from .commands import output_of, succeeds

SYNCHRONISED_MARK = Path("/run/systemd/timesync/synchronized")
RECHECK_S = 60
# Years 2000 to 2099: the hardware clock of the device holds no more.
TIME_SHAPE = re.compile(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}")
# The hardware clock keeps UTC, as systemd assumes without /etc/adjtime. Without --noadjfile
# hwclock would note the setting in /etc/adjtime: a write into the system, which a sealed
# system does not allow. Nothing of the device reads that note.
HARDWARE_CLOCK = ("hwclock", "--systohc", "--utc", "--noadjfile")


class ClockNotSetError(RuntimeError):
    """The system refused to set the clock (`date -s` failed)."""


def valid_local_time(value: str) -> bool:
    """Tell whether a text is an existing moment in the form `YYYY-MM-DDTHH:MM`."""
    if not TIME_SHAPE.fullmatch(value):
        return False
    try:
        time.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        return False  # the form is right but the moment does not exist (30 February, 24:00)
    return True


class Clock:
    """Knows whether the time comes from the network and sets it on request."""

    def __init__(self, test: bool, hardware_clock: bool) -> None:
        """Create the clock control. In test mode nothing is set."""
        self._test = test
        self._hardware_clock = hardware_clock
        self._checked: tuple[float, bool] = (0.0, False)

    def synchronised(self) -> bool:
        """Tell whether the clock is set over the network.

        systemd-timesyncd leaves a file when it is. Only while that file is missing,
        timedatectl is asked, at most once a minute.
        """
        if SYNCHRONISED_MARK.exists():
            return True
        checked_at, answer = self._checked
        if not checked_at or time.monotonic() - checked_at > RECHECK_S:
            shown = output_of("timedatectl", "show", "-p", "NTPSynchronized", timeout_s=5)
            answer = "yes" in shown
            self._checked = (time.monotonic(), answer)
        return answer

    def set_local_time(self, value: str) -> bool:
        """Set system and hardware clock to `YYYY-MM-DDTHH:MM`. False if that is no moment.

        Raises ClockNotSetError if the system clock could not be set. A hardware clock that
        cannot be written is only noted: the time holds until the device starts again.
        """
        if not valid_local_time(value):
            return False
        if self._test:
            return True
        if not succeeds("date", "-s", value.replace("T", " ") + ":00", timeout_s=20):
            raise ClockNotSetError(value)
        if self._hardware_clock and not succeeds(*HARDWARE_CLOCK, timeout_s=20):
            journal.log("the hardware clock could not be set, the time holds until a restart")
        return True
