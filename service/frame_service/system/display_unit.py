"""The systemd unit of the display on the screen: is it alive, and its watchdog.

The display turns the picture itself as the state says and needs no restart for it. It
proves that it is alive by fetching the state from the device itself (`pulse`). If it
stays silent, it is restarted.
"""

from __future__ import annotations

import math
import re
import time

from .. import journal
from .commands import SystemManager, output_of, succeeds

UNIT = "aludra-display.service"
WATCH_INTERVAL_S = 20
SILENT_S = 150
RESTART_SPACING_S = 600
REFRESH_HOUR, REFRESH_AFTER_S = 4, 20 * 3600
UNRESPONSIVE_S = 90


class DisplayUnit:
    """Knows whether the display answers and restarts it when it does not."""

    def __init__(self, manager: SystemManager) -> None:
        """Create the watch over the display. It counts as alive until it stays silent."""
        self._manager = manager
        self._last_pulse = time.monotonic()

    def pulse(self) -> None:
        """Note a sign of life of the display."""
        self._last_pulse = time.monotonic()

    def responsive(self) -> bool:
        """Tell whether the display has given a sign of life lately."""
        return time.monotonic() - self._last_pulse <= UNRESPONSIVE_S

    def _uptime(self) -> float | None:
        """Return the seconds since the display was started. None if it is not running."""
        active = output_of("systemctl", "is-active", UNIT, timeout_s=10).strip()
        if active != "active":
            return None
        shown = output_of(
            "systemctl", "show", "-p", "ActiveEnterTimestampMonotonic", UNIT, timeout_s=10
        )
        found = re.search(r"=(\d+)", shown)
        return max(0.0, time.monotonic() - int(found.group(1)) / 1e6) if found else None

    def watch(self) -> None:
        """Restart a silent display, and once a night for a refresh, forever (background work).

        Returns at once in test mode: there is no unit.
        """
        if self._manager.test:
            return
        # Never yet. Not 0: the clock counts from power-on, and a display that hangs in the
        # first minutes would wait for its restart until RESTART_SPACING_S after it.
        last_restart = -math.inf
        while True:
            time.sleep(WATCH_INTERVAL_S)
            uptime = self._uptime()
            if uptime is None:
                continue  # not running (during an installation): systemd takes care of it
            now = time.monotonic()
            silent = now - self._last_pulse > SILENT_S and uptime > SILENT_S
            hangs = silent and now - last_restart > RESTART_SPACING_S
            nightly = time.localtime().tm_hour == REFRESH_HOUR and uptime > REFRESH_AFTER_S
            if hangs or nightly:
                last_restart = self._last_pulse = now
                reason = "it does not answer" if hangs else "nightly refresh"
                journal.log(f"watchdog: the display is restarted ({reason})")
                succeeds("systemctl", "restart", UNIT, timeout_s=120)
