"""Switching to a written update in the night (docs/updates.md).

Only the sealed system has two slots. RAUC writes an update into the free one and leaves it there
(`activate-installed=false`). Its handler notes it in `update/pending.json` on the data area. The
service makes it the next system and restarts when all of this holds:
- the night rest, or between 2 and 5 o'clock where there is none,
- the charger is plugged in and the battery has at least half its charge (a device whose battery
  is not known runs on the charger: that is enough),
- nobody uses the frame: no touch or press has woken the screen within the last two minutes.
`aludra-update-switch` does the switch, the restart is the service's own, recorded as one for
an update. The owner may choose otherwise for the waiting version (update_actions.py): now
(the charger alone counts then), or later (not on its own at all). After it the health report
of the new system marks it good or the device falls back (update/health.py of the sealed
system). On a device of the old layout no update ever waits.
"""

from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .. import journal
from . import update_files
from .battery import Reading
from .screen import is_night

PENDING = "update/pending.json"
SWITCH = "/usr/local/sbin/aludra-update-switch"
LOOK_EVERY_S = 60.0
AFTER_FAILURE_S = 3600.0
# Where the frame has no night rest: the hours an update may switch in (local time)
EARLIEST_HOUR, LATEST_HOUR = 2, 5
LEAST_PERCENT = 50
SWITCH_LIMIT_S = 120


def night_hours(core: Mapping[str, Any], now: time.struct_time) -> bool:
    """Tell whether it is the time to switch: the night rest, or 2 to 5 o'clock without one."""
    if core["night_enabled"] and core["night_from"] != core["night_until"]:
        return is_night(core, now)
    return EARLIEST_HOUR <= now.tm_hour < LATEST_HOUR


def power_enough(reading: Reading | None) -> bool:
    """Tell whether the power allows a restart: charger plugged in, at least half the charge."""
    return reading is None or (reading.adapter and reading.percent >= LEAST_PERCENT)


class UpdateSwitch:
    """Watches for an update that waits, and switches to it when the time is right."""

    def __init__(  # noqa: PLR0913, PLR0917 - wired once with all it needs
        self,
        data: Path,
        core: Callable[[], Mapping[str, Any]],
        power: Callable[[], Reading | None],
        woken: Callable[[], bool],
        restart: Callable[[], None],
        program: Path = Path(SWITCH),
    ) -> None:
        """Watch the data area `data`. `woken` tells of a recent touch, `restart` restarts."""
        self._pending = data / PENDING
        self._program = program
        self._switching = threading.Lock()  # the loop and "now" of a surface never both switch
        self._core, self._power, self._woken, self._restart = core, power, woken, restart
        self.run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
        self.sleep: Callable[[float], None] = time.sleep
        self.now: Callable[[], time.struct_time] = time.localtime

    def due(self) -> bool:
        """Tell whether an update waits and the moment has come to switch to it."""
        if not self._pending.is_file():
            return False
        update = self._pending.parent
        moment = update_files.when(update, update_files.waiting_version(update))
        if moment == update_files.LATER:
            return False
        if moment == update_files.NOW:
            return power_enough(self._power())
        return (
            night_hours(self._core(), self.now())
            and power_enough(self._power())
            and not self._woken()
        )

    def switch(self) -> bool:
        """Make the waiting update the next system and restart. False if the switch failed."""
        if not self._switching.acquire(blocking=False):
            return False
        try:
            return self._switch()
        finally:
            self._switching.release()

    def _switch(self) -> bool:
        command = [str(self._program)]
        try:
            done = self.run(
                command, capture_output=True, text=True, timeout=SWITCH_LIMIT_S, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            journal.note("update switch", error)
            return False
        if done.returncode != 0:
            journal.log(f"update switch failed: {(done.stdout + done.stderr).strip()}")
            return False
        journal.log("update switch: restarting into the new system")
        self._restart()
        return True

    def step(self) -> float:
        """Switch if it is time. Return the seconds until the next look."""
        if self.due() and not self.switch():
            return AFTER_FAILURE_S
        return LOOK_EVERY_S

    def watch(self) -> None:
        """Look once a minute, for as long as the service runs (background work)."""
        while True:
            self.sleep(self.step())
