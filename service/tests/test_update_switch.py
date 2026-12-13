"""Switching to a written update: only in the night, on the charger, while nobody uses the frame."""

from __future__ import annotations

import contextlib
import functools
import io
import subprocess
import time
import unittest
from pathlib import Path
from typing import Any

from service.frame_service.settings import defaults
from service.frame_service.system import update_switch
from service.frame_service.system.battery import Reading
from service.frame_service.system.screen import Screen
from service.frame_service.system.update_switch import UpdateSwitch
from service.tests import system_samples as samples
from tests.lib.temp import temp_dir

PLUGGED = Reading(80, "Charging", adapter=True)


def at(hour: int, minute: int = 0) -> time.struct_time:
    """Return a local time of an ordinary day at this hour."""
    return time.struct_time((2026, 11, 30, hour, minute, 0, 0, 334, -1))


class SwitchCase(unittest.TestCase):
    """A data area below a test directory, a frame without night rest at 3 o'clock, plugged in."""

    def setUp(self) -> None:
        self.data = temp_dir(self)
        self.core: dict[str, Any] = defaults(0)
        self.reading: Reading | None = PLUGGED
        self.touched = False
        self.restarts = 0
        self.calls: list[list[str]] = []
        self.status = 0
        self.switch = UpdateSwitch(
            self.data,
            lambda: self.core,
            lambda: self.reading,
            lambda: self.touched,
            self.restart,
        )
        self.switch.run = self.run_switch
        self.switch.now = lambda: at(3)

    def restart(self) -> None:
        self.restarts += 1

    def run_switch(
        self, command: list[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        return subprocess.CompletedProcess(command, self.status, "", "rauc: no")

    def waiting(self) -> None:
        pending = Path(self.data, update_switch.PENDING)
        pending.parent.mkdir(parents=True, exist_ok=True)
        pending.write_text('{"slot": "B", "version": "1.3"}\n', encoding="utf-8")


class WhenTest(SwitchCase):
    """The conditions of the plan, one by one."""

    def test_nothing_waits_nothing_happens(self) -> None:
        self.assertFalse(self.switch.due())
        self.assertEqual(self.switch.step(), update_switch.LOOK_EVERY_S)
        self.assertEqual((self.calls, self.restarts), ([], 0))

    def test_without_night_rest_between_two_and_five(self) -> None:
        self.waiting()
        for hour, wanted in ((1, False), (2, True), (4, True), (5, False), (14, False)):
            self.switch.now = functools.partial(at, hour)
            self.assertEqual(self.switch.due(), wanted, hour)

    def test_with_night_rest_in_the_night_rest(self) -> None:
        self.waiting()
        self.core.update(night_enabled=True, night_from="22:00", night_until="06:30")
        for hour, wanted in ((21, False), (23, True), (3, True), (6, True), (7, False)):
            self.switch.now = functools.partial(at, hour)
            self.assertEqual(self.switch.due(), wanted, hour)

    def test_the_charger_and_half_the_battery(self) -> None:
        self.waiting()
        cases = (
            (Reading(80, "Discharging", adapter=False), False),
            (Reading(49, "Charging", adapter=True), False),
            (Reading(50, "Charging", adapter=True), True),
            (Reading(100, "Full", adapter=True), True),
            (None, True),  # no battery known: the frame runs on the charger
        )
        for reading, wanted in cases:
            self.reading = reading
            self.assertEqual(self.switch.due(), wanted, reading)

    def test_not_while_somebody_uses_the_frame(self) -> None:
        self.waiting()
        self.touched = True
        self.assertFalse(self.switch.due())


class SwitchTest(SwitchCase):
    """The switch itself: the script of the sealed system, then the restart."""

    def test_switch_then_restart(self) -> None:
        self.waiting()
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.switch.step(), update_switch.LOOK_EVERY_S)
        self.assertIn("restarting into the new system", output.getvalue())
        self.assertEqual(self.calls, [[update_switch.SWITCH]])
        self.assertEqual(self.restarts, 1)

    def test_a_failed_switch_does_not_restart_and_waits_an_hour(self) -> None:
        self.waiting()
        self.status = 1
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.switch.step(), update_switch.AFTER_FAILURE_S)
        self.assertEqual(self.restarts, 0)
        self.assertIn("update switch failed: rauc: no", output.getvalue())

    def test_a_missing_script_is_noted_not_raised(self) -> None:
        self.waiting()

        def missing(command: list[str], **_options: object) -> subprocess.CompletedProcess[str]:
            raise FileNotFoundError(command[0])

        self.switch.run = missing
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(self.switch.switch())
        self.assertEqual(self.restarts, 0)


class ScreenWokenTest(unittest.TestCase):
    """What the switch asks the screen: woken by hand in the last two minutes."""

    def test_woken_follows_wake_and_sleep(self) -> None:
        root = temp_dir(self)
        screen = Screen(samples.display_below(root), samples.settings_store(root))
        self.assertFalse(screen.woken())
        screen.wake()
        self.assertTrue(screen.woken())
        screen.sleep()
        self.assertFalse(screen.woken())


if __name__ == "__main__":
    unittest.main()
