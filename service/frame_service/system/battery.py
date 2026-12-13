"""The battery: a warning while it runs low, a clean shutdown before it is empty.

Without this the tablet simply goes dark when the battery is empty, in the middle of whatever
the file system was doing. That happened on the Odys Winpad X9, unplugged, with an empty
battery. A charger can fail the frame too: one that gives less than the frame uses (on the
Winpad X9 about 0.19 A went in while it ran) lets the battery run down with the cable in,
while the kernel may still say "Charging". Hence "charging" here means that the battery is
gaining, not only that a cable is in.

The judgement (`BatteryJudge`) is separate from reading the files, so it can be tested with
invented readings and times.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import journal
from ..device import matches

# Every half minute: the fuel gauge changes its estimate by one point every few minutes at
# most, and two readings in a row can then confirm "almost empty" within a minute.
READ_INTERVAL_S = 30
# The warning comes at 15 %, as on phones: with the screen on, the frame still runs for a good
# while, time enough to fetch the charger. It goes at 18 %, not at 16 %: the fuel gauge
# wavers by a point, and a warning must not come and go with it.
LOW_PERCENT = 15
LOW_CLEAR_PERCENT = 18
# At 5 % the frame switches itself off. The estimate of the fuel gauge is coarsest near empty,
# and below a few percent the voltage can drop away under load faster than the estimate falls.
# The margin is there so that the clean shutdown still has the power it needs.
CRITICAL_PERCENT = 5
# Readings at or below CRITICAL_PERCENT in a row before the frame announces it switches off: a
# single odd reading switches nothing off.
CRITICAL_READINGS = 2
# How long the announcement stands before the frame switches off: long enough to see it and
# plug in the charger (which calls it off), short enough that the battery still lasts.
SHUTDOWN_NOTICE_S = 60
# A charger that is too weak: plugged in, yet the battery has lost WEAK_DROP_POINTS within
# WEAK_WINDOW_S. Three points, so that a charger that pauses when the battery is full (and
# lets it sink by a point or two before it tops it up again) is not taken for a weak one.
WEAK_WINDOW_S = 30 * 60
WEAK_DROP_POINTS = 3
# The warning goes once the battery has risen this much above its lowest point since, or the
# charger is pulled out (then the warning for a low battery applies, if any).
WEAK_CLEAR_RISE_POINTS = 2
# The shutdown is asked for once (systemctl, without waiting for it). Should the frame still run
# this long afterwards (the request failed or got lost), it is asked for again, as long as the
# battery is still that low.
SHUTDOWN_RETRY_S = 120

GAINING = ("Charging", "Full")
ADAPTER_STATUSES = ("Charging", "Full", "Not charging")
LOW, WEAK_CHARGER, SHUTDOWN = "low", "weak_charger", "shutdown"


@dataclass(frozen=True)
class Reading:
    """What the power supplies say at one moment.

    `status` as the kernel writes it (`Charging`, `Discharging`, `Full`, `Not charging`).
    `adapter`: a charger is plugged in.
    """

    percent: int
    status: str
    adapter: bool


def _text(path: Path) -> str | None:
    try:
        return path.read_text().strip()
    except OSError:
        return None  # the supply does not have this value


def read_supplies(pattern: str) -> Reading | None:
    """Return what the power supplies matching the pattern say. None without a battery.

    The first supply with a charge is the battery. Whether a charger is plugged in tells the
    `online` of the other supplies (the Winpad X9: `axp288_charger`). Where no supply has
    one, the status of the battery has to do.
    """
    battery: Reading | None = None
    online: list[bool] = []
    for supply in matches(pattern):
        capacity, status = _text(supply / "capacity"), _text(supply / "status")
        if battery is None and capacity is not None and capacity.isdigit() and status:
            battery = Reading(min(int(capacity), 100), status, adapter=False)
            continue
        plugged = _text(supply / "online")
        if plugged is not None:
            online.append(plugged == "1")
    if battery is None:
        return None
    adapter = any(online) if online else battery.status in ADAPTER_STATUSES
    return Reading(battery.percent, battery.status, adapter)


class BatteryJudge:
    """Decides from reading to reading which warning stands and when to switch off.

    The warning is `low`, `weak_charger` or `shutdown` (announced: the frame switches off
    soon), or None. The device without a battery never gets a warning and is never switched
    off.
    """

    def __init__(self) -> None:
        """Start without anything known."""
        self._reset()

    def _reset(self) -> None:
        self._plugged: deque[tuple[float, int]] = deque()  # readings since the charger came
        self._weak_lowest: int | None = None  # lowest point while the charger is too weak
        self._low = False
        self._critical = 0
        self._shutdown_at: float | None = None
        self.warning: str | None = None

    def add(self, reading: Reading | None, now: float) -> bool:
        """Take one reading at the monotonic time `now`. True: switch off now."""
        if reading is None:
            self._reset()  # no battery (any more): nothing to warn of
            return False
        self._judge_charger(reading, now)
        gaining = reading.status in GAINING and self._weak_lowest is None
        if gaining:
            self._low = False
        elif reading.percent <= LOW_PERCENT:
            self._low = True
        elif reading.percent >= LOW_CLEAR_PERCENT:
            self._low = False
        self._judge_critical(reading, gaining, now)
        self.warning = self._warning()
        return self._shutdown_at is not None and now >= self._shutdown_at

    def _judge_charger(self, reading: Reading, now: float) -> None:
        """Note whether the battery sinks although the charger is plugged in."""
        if not reading.adapter:
            self._plugged.clear()
            self._weak_lowest = None
            return
        percent = reading.percent
        if self._weak_lowest is not None:
            self._weak_lowest = min(self._weak_lowest, percent)
            if percent >= self._weak_lowest + WEAK_CLEAR_RISE_POINTS:
                self._weak_lowest = None
                self._plugged.clear()  # from here on it is watched afresh
        self._plugged.append((now, percent))
        # Keep the newest reading that is at least the window old, and everything after it.
        while len(self._plugged) > 1 and now - self._plugged[1][0] >= WEAK_WINDOW_S:
            self._plugged.popleft()
        since, before = self._plugged[0]
        long_enough = now - since >= WEAK_WINDOW_S
        if self._weak_lowest is None and long_enough and before - percent >= WEAK_DROP_POINTS:
            self._weak_lowest = percent

    def _judge_critical(self, reading: Reading, gaining: bool, now: float) -> None:
        """Count the readings near empty. Announce the shutdown, or call it off."""
        # Near empty, any loss since the charger came counts: there is no time for the window.
        sinking = any(percent > reading.percent for _, percent in self._plugged)
        charged = gaining and not sinking
        if reading.percent <= CRITICAL_PERCENT and not charged:
            self._critical += 1
        else:
            self._critical = 0
            self._shutdown_at = None
        if self._critical >= CRITICAL_READINGS and self._shutdown_at is None:
            self._shutdown_at = now + SHUTDOWN_NOTICE_S

    def _warning(self) -> str | None:
        if self._shutdown_at is not None:
            return SHUTDOWN
        if self._weak_lowest is not None:
            return WEAK_CHARGER
        return LOW if self._low else None


class BatteryWatch:
    """Reads the battery every half minute, keeps the warning and switches off when empty."""

    def __init__(
        self,
        pattern: str,
        switch_off: Callable[[Reading], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Watch the supplies matching `pattern`. `switch_off(reading)` shuts the device down."""
        self._pattern = pattern
        self._switch_off = switch_off
        self._clock = clock
        self._judge = BatteryJudge()
        self._switched_off_at: float | None = None  # when the shutdown was last asked for
        self.changed: Callable[[], None] = lambda: None

    def warning(self) -> str | None:
        """Return the warning that stands: `low`, `weak_charger`, `shutdown` or None."""
        return self._judge.warning

    def check(self) -> None:
        """Read the battery once and act on it."""
        reading = read_supplies(self._pattern)
        before = self._judge.warning
        now = self._clock()
        due = self._judge.add(reading, now)
        if self._judge.warning != before:
            journal.log(f"battery: warning {self._judge.warning} ({reading})")
            self.changed()
        if not due or reading is None:
            return
        asked = self._switched_off_at
        if asked is not None and now - asked < SHUTDOWN_RETRY_S:
            return
        if asked is not None:
            journal.log("battery: the frame still runs after asking to switch off, asking again")
        self._switched_off_at = now
        self._switch_off(reading)

    def watch(self) -> None:
        """Check the battery every half minute, forever (background work)."""
        while True:
            self.check()
            time.sleep(READ_INTERVAL_S)
