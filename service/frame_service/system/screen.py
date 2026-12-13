"""The screen: brightness, switching it off at night or with the power button, waking it.

During the night rest the backlight is off. A touch, the power button or a surface can
wake the screen for a while. `sleep` switches it off until it is woken again.

A short press on the power button switches a lit screen off like on a phone: it stays off,
day or night, until the button switches it on again. A touch or `wake` does not. After a
restart of the service the screen is on.

The display switches the panel itself off (DPMS) while `mode` is not `ON`: on the tablet the
driver ignores `bl_power`. It is written here all the same, for devices whose driver follows it.

Whenever the backlight is switched, the floor of the clock rates follows (`clocks.py`): raised
while the screen is lit, the hardware minimum while it rests.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .. import journal
from ..device import Display, matches
from ..settings import SettingsStore
from .clocks import Clocks

WAKE_S = 120
WATCH_INTERVAL_S = 3
# What the screen does (`mode`): lit, resting in the night rest or after `sleep` (a touch
# wakes it), or switched off with the power button (only the button switches it on).
ON, NIGHT, OFF = "on", "night", "off"


def is_night(core: Mapping[str, Any], now: time.struct_time | None = None) -> bool:
    """Tell whether the local time lies in the night rest of the given core settings.

    The rest may span midnight. Equal start and end mean no rest.
    """
    start, end = core["night_from"], core["night_until"]
    if not core["night_enabled"] or start == end:
        return False
    moment = now or time.localtime()
    current = f"{moment.tm_hour:02d}:{moment.tm_min:02d}"
    inside = start <= current < end if start < end else (current >= start or current < end)
    return bool(inside)


class Screen:
    """Controls the backlight named in the device description."""

    def __init__(
        self, display: Display, settings: SettingsStore, clocks: Clocks | None = None
    ) -> None:
        """Create the control. The backlight is looked up on first use."""
        self._display = display
        self._settings = settings
        self._clocks = clocks
        self._backlight: Path | None = None
        self._lock = threading.Lock()
        self._awake_until = 0.0  # monotonic: a jump of the clock neither ends nor stretches it
        self._asleep = False
        self._off = False
        # Held from deciding whether the backlight is on until it has been switched.
        self._switching = threading.Lock()

    def backlight(self) -> Path | None:
        """Return the directory of the backlight, or None if the device has none."""
        if self._backlight is None:
            found = matches(self._display.backlight)
            if not found:
                return None
            self._backlight = found[0]
        return self._backlight

    def set_brightness(self, percent: int) -> None:
        """Set the brightness in percent of the maximum."""
        backlight = self.backlight()
        if backlight is None:
            return
        try:
            maximum = int((backlight / "max_brightness").read_text())
            level = max(1, round(maximum * max(1, min(100, percent)) / 100))
            (backlight / "brightness").write_text(str(level))
        except (OSError, ValueError) as error:
            journal.note("brightness", error)

    def set_power(self, on: bool) -> None:
        """Switch the backlight on or off. Switching on restores the set brightness.

        The clock rates follow, also on a device without a backlight to switch.
        """
        if self._clocks is not None:
            self._clocks.follow(on)
        backlight = self.backlight()
        if backlight is None:
            return
        try:
            state = self._display.power_on if on else self._display.power_off
            (backlight / "bl_power").write_text(state)
        except OSError as error:
            journal.note("screen power", error)
        if on:
            self.set_brightness(self._settings.core()["brightness"])

    def mode(self, core: Mapping[str, Any] | None = None) -> str:
        """Tell what the screen does right now: `ON`, `NIGHT` or `OFF` (with `core` if given)."""
        with self._lock:
            off, asleep, awake_until = self._off, self._asleep, self._awake_until
        if off:
            return OFF
        if asleep or (is_night(core or self._settings.core()) and time.monotonic() >= awake_until):
            return NIGHT
        return ON

    def dark(self, core: Mapping[str, Any] | None = None) -> bool:
        """Tell whether the screen is (to be) off right now."""
        return self.mode(core) != ON

    def woken(self) -> bool:
        """Tell whether a touch, a surface or the power button woke the screen within WAKE_S."""
        with self._lock:
            return time.monotonic() < self._awake_until

    def follow_brightness(self) -> None:
        """Apply the brightness of the settings now, unless the screen is dark.

        It is read here, under the lock, not handed over: of two changes at the same moment
        (two phones at the slider) the one stored last is the one that stays lit.
        """
        with self._switching:
            core = self._settings.core()
            if not self.dark(core):
                self.set_brightness(core["brightness"])

    def wake(self) -> None:
        """Switch the screen on for a while, also during the night rest.

        Does nothing while the screen is switched off with the power button.
        """
        with self._switching:
            self._wake()

    def wake_outside_night(self) -> str:
        """Wake the screen as `wake` does, but not out of the night rest. Return its mode then.

        For a pairing code: in the night rest a
        dark screen stays dark until a tap. One lit by a tap stays lit a while longer, as by day.
        """
        with self._switching:
            core = self._settings.core()
            if self.mode(core) == NIGHT and is_night(core):
                return NIGHT
            self._wake()
            return self.mode()

    def _wake(self) -> None:
        with self._lock:
            if self._off:
                return
            self._asleep = False
            self._awake_until = time.monotonic() + WAKE_S
        self.set_power(True)

    def sleep(self) -> None:
        """Switch the screen off until it is woken."""
        with self._switching:
            with self._lock:
                self._asleep = True
                self._awake_until = 0.0
            self.set_power(False)

    def toggle(self) -> None:
        """A short press on the power button: switch a lit screen off, a dark one on."""
        with self._switching:
            if self.dark():
                self._switch_on()
            else:
                with self._lock:
                    self._off = True
                self.set_power(False)

    def switch_on(self) -> None:
        """Switch the screen on as `wake` does, also when it is switched off with the button."""
        with self._switching:
            self._switch_on()

    def _switch_on(self) -> None:
        with self._lock:
            self._off = self._asleep = False
            self._awake_until = time.monotonic() + WAKE_S
        self.set_power(True)

    def watch_night(self) -> None:
        """Switch the backlight whenever night rest begins or ends, forever (background work)."""
        state: bool | None = None
        while True:
            # Under the lock: a press in between must not be undone by an older decision.
            with self._switching:
                dark = self.dark()
                if dark != state:
                    self.set_power(not dark)
                    state = dark
            time.sleep(WATCH_INTERVAL_S)
