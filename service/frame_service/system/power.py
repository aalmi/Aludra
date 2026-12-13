"""Power: restart, shutdown, the power button and the diagnosis report.

No press on the power button shuts down at once. The service reads the key from the input
device and judges each press (button.py): a short one switches the screen, holding it lets the
surface ask the user. Only if no surface answers, holding it switches the device off directly.
"""

from __future__ import annotations

import contextlib
import select
import struct
import threading
import time
from pathlib import Path
from typing import BinaryIO, Callable

from .. import journal
from ..device import PowerButton, matches
from .button import PressJudge
from .commands import SystemManager, succeeds

DELAY_S = 1.0
SEARCH_PAUSE_S = 5
RESEARCH_PAUSE_S = 2
EVENT_FORMAT = "llHHi"  # struct input_event: time (two longs), type, code, value
EVENT_BYTES = struct.calcsize(EVENT_FORMAT)
EVENT_KEY, KEY_DOWN, KEY_UP = 1, 1, 0  # a value of 2 repeats a held key
DIAGNOSIS = "/usr/local/bin/aludra-diagnosis"


class Power:
    """Restarts and switches off the device and watches its power button."""

    def __init__(self, manager: SystemManager, button: PowerButton) -> None:
        """Create the control for the button named in the device description."""
        self._manager = manager
        self._button = button

    def _later(self, *arguments: str) -> None:
        # a moment later, so that the answer to the request still gets out
        timer = threading.Timer(DELAY_S, self._manager.control, arguments)
        timer.daemon = True
        timer.start()

    def restart(self) -> None:
        """Restart the device in a moment."""
        self._later("reboot")

    def shutdown(self) -> None:
        """Switch the device off in a moment."""
        self._later("poweroff")

    def shutdown_now(self) -> None:
        """Switch the device off without delay."""
        self._manager.control("poweroff")

    def write_diagnosis(self) -> bool:
        """Write the diagnosis report. Tells whether that worked (takes up to two minutes)."""
        return succeeds(DIAGNOSIS, "now", timeout_s=120)

    def _has_power_key(self, device: Path) -> bool:
        words = (device / "device/capabilities/key").read_text().split()
        word, bit = divmod(self._button.key_code, 64)
        # the capability words are listed highest first, bit n of word w is key 64*w+n
        return len(words) > word and bool((int(words[-1 - word], 16) >> bit) & 1)

    def _open_button(self, device: Path, stack: contextlib.ExitStack) -> BinaryIO | None:
        try:
            if not self._has_power_key(device):
                return None
            node = Path("/dev/input", device.name)
            return stack.enter_context(node.open("rb", buffering=0))
        except (OSError, ValueError) as error:
            journal.note("power button", error, missing_ok=True)  # device just unplugged
            return None

    def _open_buttons(self, stack: contextlib.ExitStack) -> list[BinaryIO]:
        """Open every input device that has the power key. `stack` closes them."""
        candidates = (self._open_button(device, stack) for device in matches(self._button.devices))
        return [opened for opened in candidates if opened is not None]

    def _read_keys(self, sources: list[BinaryIO], wait_s: float | None) -> list[bool]:
        """Wait up to `wait_s` (None: for ever) for input. Return the power key's events.

        True stands for pressing, False for letting go. Raises OSError when an input device
        has vanished.
        """
        ready, _, _ = select.select(sources, [], [], wait_s)
        keys = []
        for source in ready:
            data = source.read(EVENT_BYTES)
            if len(data) < EVENT_BYTES:
                raise OSError("input device vanished")
            _, _, kind, code, value = struct.unpack(EVENT_FORMAT, data)
            if kind == EVENT_KEY and code == self._button.key_code and value in (KEY_DOWN, KEY_UP):
                keys.append(value == KEY_DOWN)
        return keys

    def watch_button(self, on_short: Callable[[], None], on_long: Callable[[], None]) -> None:
        """Call `on_short()` or `on_long()` for every press of the power button, forever.

        `on_long()` comes while the button is still held, as soon as it has been held long
        enough (background work). Returns at once in test mode: there is no button.
        """
        if self._manager.test:
            return
        while True:
            with contextlib.ExitStack() as stack:
                sources = self._open_buttons(stack)
                if not sources:
                    time.sleep(SEARCH_PAUSE_S)  # at boot the service starts before the button
                    continue
                self._watch(sources, self._judge(on_short, on_long))
            time.sleep(RESEARCH_PAUSE_S)

    def _judge(self, on_short: Callable[[], None], on_long: Callable[[], None]) -> PressJudge:
        long_press_s = self._button.long_press_ms / 1000
        return PressJudge(long_press_s, self._button.reports_release, on_short, on_long)

    def _watch(self, sources: list[BinaryIO], judge: PressJudge) -> None:
        """Hand the power key's events to `judge` until an input device vanishes."""
        while True:
            try:
                keys = self._read_keys(sources, judge.wait_s(time.monotonic()))
            except OSError as error:
                journal.note("power button", error)
                return  # search the devices again
            now = time.monotonic()
            for down in keys:
                judge.key(down, now)
            judge.tick(now)
