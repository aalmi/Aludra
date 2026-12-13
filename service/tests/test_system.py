"""Screen, night rest, clock and the display unit."""

from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from service.frame_service import journal
from service.frame_service.system import clock, display_unit
from service.frame_service.system import screen as screen_module
from service.frame_service.system.display_unit import DisplayUnit
from service.frame_service.system.screen import Screen, is_night
from service.tests import system_samples as samples
from service.tests.system_samples import DEFAULTS
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until


def at(clock_time: str) -> time.struct_time:
    """Return a moment of some day at the given time (`HH:MM`)."""
    return time.strptime(f"2026-11-25 {clock_time}", "%Y-%m-%d %H:%M")


class NightTest(unittest.TestCase):
    """Whether a moment lies in the night rest."""

    def night(self, start: str, end: str, now: str, switched_on: bool = True) -> bool:
        core = {"night_enabled": switched_on, "night_from": start, "night_until": end}
        return is_night(core, at(now))

    def test_window_over_midnight(self) -> None:
        inside = ("23:00", "23:59", "00:00", "03:30", "06:59")
        outside = ("07:00", "07:01", "12:00", "22:59")
        self.assertEqual([self.night("23:00", "07:00", now) for now in inside], [True] * 5)
        self.assertEqual([self.night("23:00", "07:00", now) for now in outside], [False] * 4)

    def test_window_within_a_day(self) -> None:
        inside = ("01:00", "03:00", "04:59")
        outside = ("00:00", "00:59", "05:00", "23:59")
        self.assertEqual([self.night("01:00", "05:00", now) for now in inside], [True] * 3)
        self.assertEqual([self.night("01:00", "05:00", now) for now in outside], [False] * 4)

    def test_equal_times_mean_no_rest(self) -> None:
        for now in ("00:00", "07:00", "07:01", "23:59"):
            self.assertFalse(self.night("07:00", "07:00", now), now)
        self.assertFalse(
            is_night({"night_enabled": True, "night_from": "07:00", "night_until": "07:00"})
        )

    def test_switched_off(self) -> None:
        for now in ("00:00", "03:00", "23:30"):
            self.assertFalse(self.night("23:00", "07:00", now, switched_on=False), now)
        self.assertFalse(is_night(DEFAULTS, at("03:00")))


class ScreenTest(unittest.TestCase):
    """The backlight is driven through the files the kernel offers (here: a directory)."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        journal._last_note.clear()
        self.backlight = samples.make_backlight(self.root)
        self.settings = samples.settings_store(self.root)
        self.screen = Screen(samples.display_below(self.root), self.settings)

    def value(self, name: str) -> str:
        return (self.backlight / name).read_text()

    def night(self, is_it: bool) -> None:
        """Let it be night (or day) for the rest of the test."""
        patch = mock.patch.object(screen_module, "is_night", return_value=is_it)
        patch.start()
        self.addCleanup(patch.stop)

    def test_brightness_is_scaled_to_the_maximum(self) -> None:
        self.assertEqual(self.screen.backlight(), self.backlight)
        for percent, level in (
            (50, "100"),
            (100, "200"),
            (33, "66"),
            (1, "2"),
            (0, "2"),
            (500, "200"),
        ):
            self.screen.set_brightness(percent)
            self.assertEqual(self.value("brightness"), level, percent)
        (self.backlight / "max_brightness").write_text("20")
        self.screen.set_brightness(1)
        self.assertEqual(self.value("brightness"), "1", "never 0: that would be a black screen")

    def test_power_values(self) -> None:
        self.settings.change_core({"brightness": 40})
        self.screen.set_power(False)
        self.assertEqual((self.value("bl_power"), self.value("brightness")), ("4", "0\n"))
        self.screen.set_power(True)
        self.assertEqual((self.value("bl_power"), self.value("brightness")), ("0", "80"))

    def test_the_brightness_stored_last_is_the_one_that_stays(self) -> None:
        self.settings.change_core({"brightness": 30})
        self.settings.change_core({"brightness": 70})  # a second phone, a moment later
        self.screen.follow_brightness()  # the effect of the first change comes late
        self.assertEqual(self.value("brightness"), "140")
        self.night(True)
        self.settings.change_core({"brightness": 40})
        self.screen.follow_brightness()
        self.assertEqual(self.value("brightness"), "140", "a dark screen waits")

    def test_wake_and_sleep(self) -> None:
        self.night(True)
        self.assertTrue(self.screen.dark())
        self.screen.wake()
        self.assertFalse(self.screen.dark(), "woken: on for a while, also at night")
        self.assertEqual((self.value("bl_power"), self.value("brightness")), ("0", "200"))
        self.screen.sleep()
        self.assertTrue(self.screen.dark())
        self.assertEqual(self.value("bl_power"), "4")
        with mock.patch.object(screen_module, "WAKE_S", 0):
            self.screen.wake()
        self.assertTrue(self.screen.dark(), "the time awake is over")

    def test_dark_by_day_only_when_put_to_sleep(self) -> None:
        self.night(False)
        self.assertFalse(self.screen.dark())
        self.assertFalse(self.screen.dark(DEFAULTS))
        self.screen.sleep()
        self.assertTrue(self.screen.dark())
        self.screen.wake()
        self.assertFalse(self.screen.dark())

    def test_waking_for_a_code_leaves_the_night_rest_dark(self) -> None:
        self.night(True)
        self.screen.set_power(False)  # as the watch of the night switches it
        self.assertEqual(self.screen.wake_outside_night(), screen_module.NIGHT)
        self.assertEqual(self.value("bl_power"), "4", "dark until a tap")
        self.screen.wake()  # the tap
        with mock.patch.object(screen_module, "WAKE_S", 300):
            self.assertEqual(self.screen.wake_outside_night(), screen_module.ON)
        self.assertGreater(self.screen._awake_until, time.monotonic() + 200, "lit a while longer")
        self.screen.toggle()  # the power button
        self.assertEqual(self.screen.wake_outside_night(), screen_module.OFF)
        self.assertEqual(self.value("bl_power"), "4")

    def test_waking_for_a_code_by_day_wakes(self) -> None:
        self.night(False)
        self.screen.sleep()
        self.assertEqual(self.screen.wake_outside_night(), screen_module.ON)
        self.assertEqual((self.value("bl_power"), self.value("brightness")), ("0", "200"))
        self.screen.toggle()
        self.assertEqual(self.screen.wake_outside_night(), screen_module.OFF, "the button rules")
        self.assertEqual(self.value("bl_power"), "4")

    def test_device_without_backlight(self) -> None:
        other = temp_dir(self)
        screen = Screen(samples.display_below(other), self.settings)
        self.assertIsNone(screen.backlight())

        def use_it() -> None:
            screen.set_brightness(50)
            screen.wake()
            screen.sleep()

        _, lines = samples.printed(use_it)
        self.assertEqual(lines, [])
        backlight = samples.make_backlight(other)
        screen.set_brightness(50)
        self.assertEqual((backlight / "brightness").read_text(), "100", "found once it appears")

    def test_unreadable_backlight_is_reported(self) -> None:
        (self.backlight / "max_brightness").write_text("many")
        (self.backlight / "bl_power").unlink()
        (self.backlight / "bl_power").mkdir()
        _, lines = samples.printed(lambda: self.screen.set_power(True))
        self.assertEqual(
            sorted(line.split(":")[0] for line in lines), ["brightness", "screen power"]
        )
        self.assertEqual(self.value("brightness"), "0\n")

    def test_watching_the_night(self) -> None:
        night = threading.Event()
        stop = threading.Event()

        def dark() -> bool:
            if stop.is_set():
                raise SystemExit  # ends the endless loop of the watcher quietly
            return night.is_set()

        self.addCleanup(stop.set)
        with (
            mock.patch.object(self.screen, "dark", dark),
            mock.patch.object(screen_module, "WATCH_INTERVAL_S", 0.01),
        ):
            watcher = threading.Thread(target=self.screen.watch_night, daemon=True)
            watcher.start()
            self.assertTrue(wait_until(lambda: self.value("brightness") == "200", timeout=5))
            night.set()
            self.assertTrue(wait_until(lambda: self.value("bl_power") == "4", timeout=5))
            night.clear()
            self.assertTrue(wait_until(lambda: self.value("bl_power") == "0", timeout=5))
            stop.set()
            watcher.join(timeout=5)
        self.assertFalse(watcher.is_alive())


class ClockTest(unittest.TestCase):
    """Which texts are a moment the clock can be set to."""

    def test_valid_local_time(self) -> None:
        invalid = (
            "2026-99-99T99:99",
            "2026-02-30T10:00",
            "2026-11-25T24:00",
            "1850-01-01T00:00",
            "2026-11-25T12:34\n",
            "2026-11-25T12:3\u0664",  # Arabic-Indic digit four
            "2026-11-25 12:34",
            "2026-11-25T12:34:56",
            "2100-01-01T00:00",
            "",
        )
        for value in invalid:
            self.assertFalse(clock.valid_local_time(value), value)
        for value in ("2026-11-25T12:34", "2028-02-29T23:59", "2000-01-01T00:00"):
            self.assertTrue(clock.valid_local_time(value), value)

    def test_setting_the_time_in_test_mode_runs_nothing(self) -> None:
        with mock.patch.object(clock, "succeeds", return_value=True) as run:
            tested = clock.Clock(test=True, hardware_clock=True)
            self.assertTrue(tested.set_local_time("2026-11-25T12:34"))
            self.assertFalse(tested.set_local_time("2026-02-30T10:00"))
            run.assert_not_called()
            real = clock.Clock(test=False, hardware_clock=True)
            self.assertFalse(real.set_local_time("2026-11-25T12:34; reboot"))
            run.assert_not_called()
            self.assertTrue(real.set_local_time("2026-11-25T12:34"))
            self.assertEqual(run.call_args_list[0].args, ("date", "-s", "2026-11-25 12:34:00"))
            hardware = ("hwclock", "--systohc", "--utc", "--noadjfile")
            self.assertEqual(run.call_args_list[1].args, hardware)
            clock.Clock(test=False, hardware_clock=False).set_local_time("2026-11-25T12:34")
            self.assertEqual(run.call_count, 3)

    def test_the_hardware_clock_writes_nothing_into_the_system(self) -> None:
        """No note in /etc/adjtime: a sealed system cannot be written (docs/updates.md)."""
        with mock.patch.object(clock, "succeeds", return_value=True) as run:
            clock.Clock(False, True).set_local_time("2026-11-25T12:34")
        hardware = run.call_args_list[1].args
        self.assertIn("--noadjfile", hardware)
        self.assertIn(
            "--utc", hardware, "without the file hwclock has to be told what the clock keeps"
        )

    def test_a_clock_the_system_refuses_to_set_is_an_error(self) -> None:
        real = clock.Clock(test=False, hardware_clock=True)
        with mock.patch.object(clock, "succeeds", return_value=False) as run:
            with self.assertRaises(clock.ClockNotSetError):
                real.set_local_time("2026-11-25T12:34")
            self.assertEqual(run.call_count, 1, "the hardware clock is not written then")
        with (
            mock.patch.object(clock, "succeeds", side_effect=[True, False]),
            mock.patch("service.frame_service.system.clock.journal.log") as noted,
        ):
            self.assertTrue(real.set_local_time("2026-11-25T12:34"), "the system clock is set")
        noted.assert_called_once()

    def test_synchronised(self) -> None:
        mark = temp_dir(self) / "synchronized"
        answers = ["NTPSynchronized=no\n", "NTPSynchronized=yes\n"]
        with (
            mock.patch.object(clock, "SYNCHRONISED_MARK", mark),
            mock.patch.object(clock, "output_of", side_effect=answers) as run,
        ):
            tested = clock.Clock(test=True, hardware_clock=False)
            self.assertFalse(tested.synchronised())
            self.assertFalse(tested.synchronised())
            self.assertEqual(run.call_count, 1, "asked at most once a minute")
            mark.touch()
            self.assertTrue(tested.synchronised())
            self.assertEqual(run.call_count, 1, "the mark of timesyncd needs no question")
            mark.unlink()
            tested._checked = (time.monotonic() - clock.RECHECK_S - 1, False)
            self.assertTrue(tested.synchronised())
            self.assertEqual(run.call_count, 2)


class DisplayUnitTest(unittest.TestCase):
    """The display counts as alive while it asks for the state, and is restarted when silent."""

    def setUp(self) -> None:
        self.manager = samples.RecordingManager()
        self.unit = DisplayUnit(self.manager)

    def watched_at(self, now: float) -> list[tuple[str, ...]]:
        """Run the watchdog over a silent display with the clock at `now`. Return its commands."""
        self.manager.test = False
        self.unit._last_pulse = 0.0
        asked: list[tuple[str, ...]] = []

        def answer(*command: str, **_options: float) -> str:
            asked.append(command)
            if len(asked) > 10:
                raise SystemExit  # it only looks, round after round: no restart
            return "active\n" if "is-active" in command else "ActiveEnterTimestampMonotonic=0\n"

        def restarted(*command: str, **_options: float) -> bool:
            asked.append(command)
            raise SystemExit  # ends the endless loop of the watchdog

        noon = time.struct_time((2026, 1, 1, 12, 0, 0, 3, 1, 0))
        with (
            mock.patch.object(display_unit, "WATCH_INTERVAL_S", 0),
            mock.patch.object(time, "monotonic", return_value=now),
            mock.patch.object(time, "localtime", return_value=noon),
            mock.patch.object(display_unit, "output_of", answer),
            mock.patch.object(display_unit, "succeeds", restarted),
            self.assertRaises(SystemExit),
        ):
            samples.printed(self.unit.watch)
        return asked

    def test_watchdog_restarts_the_silent_display(self) -> None:
        asked = self.watched_at(10 * display_unit.RESTART_SPACING_S)
        self.assertEqual({command[-1] for command in asked}, {"aludra-display.service"})
        self.assertEqual(asked[-1][:2], ("systemctl", "restart"))

    def test_watchdog_does_not_wait_for_minutes_after_power_on(self) -> None:
        """The clock of the watchdog counts from power-on (Linux)."""
        shortly_after_power_on = display_unit.SILENT_S + 30.0
        self.assertLess(shortly_after_power_on, display_unit.RESTART_SPACING_S)
        asked = self.watched_at(shortly_after_power_on)
        self.assertEqual(asked[-1][:2], ("systemctl", "restart"), "silent for long enough")

    def test_a_display_that_does_not_run_is_left_to_systemd(self) -> None:
        self.manager.test = False
        looks: list[tuple[str, ...]] = []

        def answer(*command: str, **_options: float) -> str:
            looks.append(command)
            if len(looks) == 3:
                raise SystemExit  # ends the endless loop of the watchdog
            return "inactive\n"

        self.unit._last_pulse = time.monotonic() - 10 * display_unit.SILENT_S
        with (
            mock.patch.object(display_unit, "WATCH_INTERVAL_S", 0),
            mock.patch.object(display_unit, "output_of", answer),
            mock.patch.object(display_unit, "succeeds") as restart,
            self.assertRaises(SystemExit),
        ):
            self.unit.watch()
        restart.assert_not_called()
        self.assertEqual({command[1] for command in looks}, {"is-active"})

    def test_signs_of_life(self) -> None:
        self.assertTrue(self.unit.responsive())
        self.unit._last_pulse = time.monotonic() - display_unit.UNRESPONSIVE_S - 1
        self.assertFalse(self.unit.responsive())
        self.unit.pulse()
        self.assertTrue(self.unit.responsive())
        self.unit.watch()  # test mode: there is no unit to watch, it returns at once
