"""The full screen of the photos: the switch, its schedule and what the button asks for."""

from __future__ import annotations

import functools
import os
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service import day_window, fullscreen
from service.frame_service.settings import SettingsStore, checked, defaults
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir

EVENING = {
    "fullscreen": True,
    "fullscreen_schedule": True,
    "fullscreen_from": "18:00",
    "fullscreen_until": "23:00",
}


def at(moment: str) -> float:
    """Return the Unix time of a local moment (`YYYY-MM-DD HH:MM`)."""
    return time.mktime(time.strptime(moment, "%Y-%m-%d %H:%M"))


class FullscreenCase(unittest.TestCase):
    """The service runs in a zone with summer time."""

    def setUp(self) -> None:
        zone = mock.patch.dict(os.environ, {"TZ": "Europe/Berlin"})
        zone.start()
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(zone.stop)

    @staticmethod
    def core(**changes: Any) -> dict[str, Any]:
        return {**defaults(rotation=0), **EVENING, **changes}

    def press(self, core: dict[str, Any], show: bool, moment: float) -> dict[str, Any]:
        """Return the core settings after the button, every value one that can be stored."""
        wanted = fullscreen.chosen({"fullscreen_now": show}, core, moment)
        self.assertNotIn("fullscreen_now", wanted)
        return {**core, **{key: checked(key, value) for key, value in wanted.items()}}


class ScheduleTest(FullscreenCase):
    """When the photos use the whole screen by themselves."""

    def shown(self, core: dict[str, Any], *times: str) -> list[bool]:
        return [fullscreen.shows(core, at(f"2026-12-23 {clock}")) for clock in times]

    def test_only_in_the_window(self) -> None:
        times = ("17:59", "18:00", "22:59", "23:00")
        self.assertEqual(self.shown(self.core(), *times), [False, True, True, False])

    def test_over_midnight(self) -> None:
        core = self.core(fullscreen_from="22:00", fullscreen_until="06:00")
        times = ("21:59", "22:00", "00:00", "05:59", "06:00")
        self.assertEqual(self.shown(core, *times), [False, True, True, True, False])

    def test_equal_times_are_the_whole_day(self) -> None:
        core = self.core(fullscreen_until="18:00")
        self.assertEqual(self.shown(core, "00:00", "12:00", "18:00"), [True] * 3)

    def test_the_switch_decides_without_a_schedule_and_over_it(self) -> None:
        self.assertEqual(self.shown(self.core(fullscreen_schedule=False), "12:00"), [True])
        self.assertEqual(self.shown(self.core(fullscreen=False), "19:00"), [False])


class ButtonTest(FullscreenCase):
    """What the button asks for holds until the schedule changes anyway."""

    def test_away_in_the_evening_and_back_the_next(self) -> None:
        core = self.press(self.core(), False, at("2026-12-23 20:00"))
        self.assertTrue(core["fullscreen"], "the schedule stays")
        for moment, shows in (
            ("2026-12-23 20:00", False),
            ("2026-12-23 22:59", False),
            ("2026-12-24 17:59", False),
            ("2026-12-24 18:00", True),
        ):
            self.assertIs(fullscreen.shows(core, at(moment)), shows, moment)

    def test_there_at_night_until_the_window_next_begins(self) -> None:
        core = self.press(self.core(), True, at("2026-12-31 23:30"))
        for moment, shows in (
            ("2026-12-31 23:30", True),
            ("2027-01-01 17:59", True),
            ("2027-01-01 18:00", True),
            ("2027-01-01 22:59", True),
            ("2027-01-01 23:00", False),
        ):
            self.assertIs(fullscreen.shows(core, at(moment)), shows, moment)

    def test_without_a_schedule_it_is_the_switch(self) -> None:
        core = self.core(fullscreen_schedule=False)
        off = self.press(core, False, at("2026-12-23 20:00"))
        self.assertEqual((off["fullscreen"], off["fullscreen_held"]), (False, None))
        self.assertTrue(self.press(off, True, at("2026-12-23 20:00"))["fullscreen"])

    def test_on_and_off_again_does_not_bring_an_old_schedule_back(self) -> None:
        core = self.press(self.core(fullscreen=False), True, at("2026-12-23 12:00"))
        for moment in ("2026-12-23 12:01", "2026-12-23 18:30", "2026-12-24 03:00"):
            self.assertTrue(fullscreen.shows(core, at(moment)), moment)
        core = self.press(core, False, at("2026-12-23 12:05"))
        for moment in ("2026-12-23 12:06", "2026-12-23 18:30", "2026-12-24 18:30"):
            self.assertFalse(fullscreen.shows(core, at(moment)), moment)

    def test_with_equal_times_it_is_the_switch(self) -> None:
        core = self.press(self.core(fullscreen_until="18:00"), False, at("2026-12-23 12:00"))
        self.assertEqual((core["fullscreen"], core["fullscreen_held"]), (False, None))

    def test_a_new_choice_ends_it(self) -> None:
        evening = at("2026-12-23 20:00")
        core = self.press(self.core(), False, evening)
        for key, value in (
            ("fullscreen", True),
            ("fullscreen_schedule", True),
            ("fullscreen_from", "17:30"),
            ("fullscreen_until", "22:30"),
            ("time_zone", "Europe/Vienna"),
        ):
            after = {**core, **fullscreen.chosen({key: value}, core, evening)}
            self.assertTrue(fullscreen.shows(after, evening), key)
        self.assertNotIn("fullscreen_held", fullscreen.chosen({"shuffle": True}, core, evening))

    def test_held_by_a_clock_that_was_wrong_does_not_count(self) -> None:
        core = self.press(self.core(), False, at("2031-01-01 20:00"))
        self.assertTrue(fullscreen.shows(core, at("2026-12-23 20:00")))


class StoredTest(FullscreenCase):
    """What the button asked for is worked out with the settings that hold, and kept."""

    def store(self, folder: Path) -> SettingsStore:
        return SettingsStore(
            folder / "settings.json", WriteWindow(active=False), defaults(rotation=0)
        )

    def test_outlives_a_restart(self) -> None:
        folder, evening = temp_dir(self), at("2026-12-23 20:00")
        press = functools.partial(fullscreen.chosen, at=evening)
        store = self.store(folder)
        store.change_core(EVENING)
        store.change_core({"fullscreen_now": False}, complete=press)
        self.assertFalse(fullscreen.shows(self.store(folder).core(), evening + 60))

    def test_sees_what_a_change_just_before_it_stored(self) -> None:
        """The button waits for a write on its way and then knows the schedule it chose."""
        folder, evening = temp_dir(self), at("2026-12-23 20:00")
        store = self.store(folder)
        store.change_core({"fullscreen": True})
        inside, go_on = threading.Event(), threading.Event()

        def slowly(_before: Any, _after: Any, _document: Any) -> None:
            inside.set()
            go_on.wait(5)

        button = functools.partial(fullscreen.chosen, at=evening)
        first = threading.Thread(target=store.change_core, args=(EVENING, slowly))
        second = threading.Thread(
            target=store.change_core, args=({"fullscreen_now": False}, None, button)
        )
        first.start()
        self.assertTrue(inside.wait(5))
        second.start()
        go_on.set()
        first.join(5)
        second.join(5)
        core = store.core()
        self.assertTrue(core["fullscreen"] and core["fullscreen_schedule"], "the plan stays")
        self.assertFalse(fullscreen.shows(core, evening))


class EdgeTest(FullscreenCase):
    """The next change of a window, also on the days the clock is changed."""

    def test_summer_time_begins_and_ends(self) -> None:
        for before, edge in (
            ("2026-03-28 23:30", "2026-03-29 18:00"),
            ("2026-10-24 23:30", "2026-10-25 18:00"),
        ):
            self.assertEqual(day_window.next_edge("18:00", "23:00", at(before)), at(edge), before)

    def test_a_moment_on_the_edge_goes_to_the_next(self) -> None:
        moment = at("2026-12-23 18:00")
        self.assertEqual(day_window.next_edge("18:00", "23:00", moment), at("2026-12-23 23:00"))
