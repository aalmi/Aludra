"""The screen switched off and on with the power button, by day and in the night rest."""

from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from service.frame_service import journal
from service.frame_service.system import screen as screen_module
from service.frame_service.system.screen import NIGHT, OFF, ON, Screen
from service.tests import system_samples as samples
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until


class ScreenOffTest(unittest.TestCase):
    """A short press switches a lit screen off until the next press, a dark one on."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        journal._last_note.clear()
        self.backlight = samples.make_backlight(self.root)
        self.settings = samples.settings_store(self.root)
        self.screen = Screen(samples.display_below(self.root), self.settings)
        self.is_night = False
        patch = mock.patch.object(screen_module, "is_night", lambda *_: self.is_night)
        patch.start()
        self.addCleanup(patch.stop)

    def lit(self) -> bool:
        return (self.backlight / "bl_power").read_text() == "0"

    def test_short_presses_by_day(self) -> None:
        self.assertEqual(self.screen.mode(), ON)
        self.screen.toggle()
        self.assertEqual((self.screen.mode(), self.screen.dark()), (OFF, True))
        self.assertFalse(self.lit(), "the backlight goes off at once")
        self.screen.toggle()
        self.assertEqual(self.screen.mode(), ON)
        self.assertTrue(self.lit())
        self.assertEqual((self.backlight / "brightness").read_text(), "200", "brightness is back")

    def test_neither_a_touch_nor_the_night_ending_switches_it_on(self) -> None:
        self.screen.toggle()
        self.screen.wake()  # what a tap on the dark screen or the settings ask for
        self.assertEqual(self.screen.mode(), OFF)
        self.assertFalse(self.lit())
        self.is_night = True
        self.assertEqual(self.screen.mode(), OFF, "off stays off in the night rest")
        self.is_night = False
        self.assertEqual(self.screen.mode(), OFF, "and when the night rest ends")

    def test_press_in_the_night_rest_wakes_for_a_while_and_again_switches_off(self) -> None:
        self.is_night = True
        self.assertEqual(self.screen.mode(), NIGHT)
        self.screen.toggle()
        self.assertEqual(self.screen.mode(), ON, "on for the usual time of waking")
        self.assertTrue(self.lit())
        self.screen.toggle()
        self.assertEqual(self.screen.mode(), OFF)
        self.is_night = False
        self.assertEqual(self.screen.mode(), OFF, "the morning does not switch it on")
        with mock.patch.object(screen_module, "WAKE_S", 0):
            self.is_night = True
            self.screen.toggle()
        self.assertEqual(self.screen.mode(), NIGHT, "the time awake is over: night rest again")

    def test_a_jump_of_the_clock_neither_ends_nor_stretches_the_waking(self) -> None:
        self.is_night = True
        self.screen.wake()
        jumps = (-86_400 * 365, 86_400 * 365)  # set back after an empty battery, then synchronised
        for jump in jumps:
            with mock.patch.object(time, "time", lambda jump=jump: 1.8e9 + jump):
                self.assertEqual(self.screen.mode(), ON, jump)

    def test_question_switches_the_screen_on_from_any_state(self) -> None:
        for darken in (self.screen.toggle, self.screen.sleep):
            darken()
            self.screen.switch_on()
            self.assertEqual(self.screen.mode(), ON, darken.__name__)
            self.assertTrue(self.lit())
        self.is_night = True
        self.screen.switch_on()
        self.assertEqual(self.screen.mode(), ON)

    def test_a_press_switches_on_what_sleep_put_out(self) -> None:
        self.screen.sleep()
        self.assertEqual(self.screen.mode(), NIGHT, "a touch wakes it")
        self.screen.toggle()
        self.assertEqual(self.screen.mode(), ON)

    def test_after_a_restart_the_screen_is_on(self) -> None:
        self.screen.toggle()
        self.assertFalse(self.lit())
        restarted = Screen(samples.display_below(self.root), self.settings)
        self.assertEqual(restarted.mode(), ON)
        stop = threading.Event()
        dark = restarted.dark

        def watched_dark() -> bool:
            if stop.is_set():
                raise SystemExit  # ends the endless loop of the watcher quietly
            return dark()

        self.addCleanup(stop.set)
        with (
            mock.patch.object(restarted, "dark", watched_dark),
            mock.patch.object(screen_module, "WATCH_INTERVAL_S", 0.01),
        ):
            watcher = threading.Thread(target=restarted.watch_night, daemon=True)
            watcher.start()
            self.assertTrue(wait_until(self.lit, timeout=5), "the backlight comes on again")
            stop.set()
            watcher.join(timeout=5)

    def test_watch_of_the_night_does_not_undo_a_press(self) -> None:
        decided, go_on, stop = threading.Event(), threading.Event(), threading.Event()
        dark = self.screen.dark

        def slow_dark() -> bool:
            if stop.is_set():
                raise SystemExit  # ends the endless loop of the watcher quietly
            answer = dark()
            decided.set()
            go_on.wait(5)
            return answer

        self.is_night = True
        self.addCleanup(stop.set)
        with (
            mock.patch.object(self.screen, "dark", slow_dark),
            mock.patch.object(screen_module, "WATCH_INTERVAL_S", 0.01),
        ):
            watcher = threading.Thread(target=self.screen.watch_night, daemon=True)
            watcher.start()
            self.assertTrue(decided.wait(5), "the watch has decided: dark")
            presser = threading.Thread(target=self.screen.switch_on, daemon=True)
            presser.start()
            time.sleep(0.1)  # the press waits until the watch has switched as it decided
            go_on.set()
            presser.join(timeout=5)
            # The watcher writes the file of the backlight too, and a write empties it for a
            # moment: it is read only once the watcher has ended.
            stop.set()
            watcher.join(timeout=5)
            self.assertTrue(self.lit(), "the press came last and stands")
        self.assertEqual(self.screen.mode(), ON)
