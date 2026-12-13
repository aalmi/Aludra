"""Tests of the data part of the plugin `sky` against known astronomy."""

from __future__ import annotations

import calendar
import datetime
import json
import os
import time
import unittest
from typing import Any
from unittest import mock

from frame_kit import astro

from plugins.sky import source

BERLIN = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
SVALBARD = {"name": "Longyearbyen", "lat": 78.2, "lon": 15.6}
MINUTE_S = 60
HOUR_S = 3600


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> int:
    """Return a moment of UTC as Unix seconds."""
    return calendar.timegm((year, month, day, hour, minute, 0))


NOON = utc(2026, 11, 25, 11)  # 12:00 in Berlin


def round_or_none(seconds: float | None) -> int | None:
    """Return a time as the data part gives it: whole seconds, or None."""
    return None if seconds is None else round(seconds)


class SkyTest(unittest.TestCase):
    """Base: the device is in Berlin's time zone and its clock stands still."""

    def setUp(self) -> None:
        zone = mock.patch.dict(os.environ, {"TZ": "Europe/Berlin"})
        zone.start()
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(zone.stop)
        self.now: float = NOON
        clock = mock.patch.object(time, "time", self.clock)
        clock.start()
        self.addCleanup(clock.stop)

    def clock(self) -> float:
        return self.now

    def fetch(self, place: Any = BERLIN) -> dict[str, Any]:
        return source.fetch(
            {
                "settings": {},
                "context": {"place": place},
                "previous": None,
                "changed": False,
                "files_dir": "",
            }
        )


class GoodCase(SkyTest):
    """Berlin on 25 November 2026."""

    def test_complete_shape_of_the_readme(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data", "next_s"})
        data = result["data"]
        self.assertEqual(set(data), {"place", "date", "sun", "polar", "moon", "computed"})
        self.assertIsNone(data["polar"], "the sun rises and sets")
        self.assertEqual(data["place"], {"lat": 52.52, "lon": 13.405})
        self.assertEqual(data["date"], "2026-11-25")
        self.assertEqual(set(data["sun"]), {"rise", "set"})
        self.assertEqual(
            set(data["moon"]),
            {"phase_deg", "illuminated_percent", "next_full", "next_new", "rise", "set"},
        )
        whole_seconds = [
            *data["sun"].values(),
            *(data["moon"][key] for key in ("next_full", "next_new", "rise", "set")),
            data["moon"]["illuminated_percent"],
            data["computed"],
        ]
        for value in whole_seconds:
            self.assertIs(type(value), int)
        self.assertIsInstance(data["moon"]["phase_deg"], float)
        self.assertEqual(data["moon"]["phase_deg"], round(data["moon"]["phase_deg"], 1))
        self.assertEqual(data["computed"], NOON)
        json.dumps(data)

    def test_sun_rises_and_sets_as_the_almanac_says(self) -> None:
        sun = self.fetch()["data"]["sun"]
        self.assertAlmostEqual(sun["rise"], utc(2026, 11, 25, 6, 45), delta=5 * MINUTE_S)
        self.assertAlmostEqual(sun["set"], utc(2026, 11, 25, 15, 0), delta=5 * MINUTE_S)

    def test_moon_is_just_past_full(self) -> None:
        moon = self.fetch()["data"]["moon"]
        self.assertTrue(185 < moon["phase_deg"] < 195, moon["phase_deg"])
        self.assertGreaterEqual(moon["illuminated_percent"], 98)
        self.assertLessEqual(moon["illuminated_percent"], 100)

    def test_next_new_and_full_moon(self) -> None:
        moon = self.fetch()["data"]["moon"]
        self.assertAlmostEqual(moon["next_new"], utc(2026, 12, 9, 0, 52), delta=2 * HOUR_S)
        self.assertAlmostEqual(moon["next_full"], utc(2026, 12, 24, 1, 28), delta=2 * HOUR_S)

    def test_full_moon_of_november(self) -> None:
        full = astro.next_phase(utc(2026, 11, 23), 180)
        self.assertAlmostEqual(full, utc(2026, 11, 24, 14, 53), delta=1.5 * HOUR_S)

    def test_moon_rises_at_dusk_and_sets_in_the_morning(self) -> None:
        # The day after full moon the moon is up all night: it rises around sunset and has set
        # in the morning. Both crossings are on the horizon within the precision of the formula.
        moon = self.fetch()["data"]["moon"]
        self.assertAlmostEqual(moon["rise"], utc(2026, 11, 25, 15, 0), delta=45 * MINUTE_S)
        self.assertAlmostEqual(moon["set"], utc(2026, 11, 25, 8, 15), delta=45 * MINUTE_S)
        for moment in (moon["rise"], moon["set"]):
            self.assertAlmostEqual(astro.moon_altitude_deg(moment, 52.52, 13.405), 0, delta=0.1)

    def test_times_belong_to_the_day_of_the_device(self) -> None:
        self.now = utc(2026, 11, 25, 23, 30)  # 00:30 on 26 November in Berlin
        data = self.fetch()["data"]
        self.assertEqual(data["date"], "2026-11-26")
        self.assertAlmostEqual(data["sun"]["rise"], utc(2026, 11, 26, 6, 47), delta=5 * MINUTE_S)
        day_start, day_end = utc(2026, 11, 25, 23), utc(2026, 11, 26, 23)
        for moment in (data["moon"]["rise"], data["moon"]["set"]):
            self.assertTrue(moment is None or day_start <= moment <= day_end)


class WithoutTimes(SkyTest):
    """Cases in which there is no rise and set. The plugin never answers `setup`."""

    def assert_phase_only(self, data: dict[str, Any]) -> None:
        self.assertIsNone(data["sun"])
        self.assertIsNone(data["moon"]["rise"])
        self.assertIsNone(data["moon"]["set"])
        self.assertTrue(185 < data["moon"]["phase_deg"] < 195)
        self.assertIs(type(data["moon"]["next_full"]), int)
        self.assertIs(type(data["moon"]["next_new"]), int)

    def test_no_place(self) -> None:
        data = self.fetch(place=None)["data"]
        self.assertIsNone(data["place"])
        self.assertEqual(data["date"], "2026-11-25")
        self.assert_phase_only(data)

    def test_place_without_usable_coordinates(self) -> None:
        for place in ({"name": "x"}, {"lat": "52", "lon": 13}, {"lat": 91, "lon": 0}, "Berlin"):
            data = self.fetch(place=place)["data"]
            self.assertIsNone(data["place"])
            self.assert_phase_only(data)

    def test_polar_night(self) -> None:
        self.now = utc(2026, 12, 15, 11)
        data = self.fetch(place=SVALBARD)["data"]
        self.assertEqual(data["place"], {"lat": 78.2, "lon": 15.6})
        self.assertIsNone(data["sun"])
        self.assertEqual(data["polar"], "night", "the display tells this from having no place")
        # The moon rises and sets also when the sun does not.
        rise, down = astro.moon_times(78.2, 15.6, datetime.date(2026, 12, 15))
        self.assertTrue(rise is not None or down is not None, "a day the moon crosses the horizon")
        self.assertEqual(
            (data["moon"]["rise"], data["moon"]["set"]), (round_or_none(rise), round_or_none(down))
        )

    def test_polar_day(self) -> None:
        self.now = utc(2026, 6, 15, 11)
        data = self.fetch(place=SVALBARD)["data"]
        self.assertIsNone(data["sun"])
        self.assertEqual(data["polar"], "day")
        self.assertEqual(self.fetch(place=None)["data"]["polar"], None, "without a place: unknown")

    def test_moon_that_does_not_rise_today(self) -> None:
        rise, down = astro.moon_times(52.52, 13.405, datetime.date(2026, 11, 25))
        self.assertIsNotNone(rise)
        self.assertIsNotNone(down)
        days = [datetime.date(2026, 11, 1) + datetime.timedelta(days=n) for n in range(30)]
        times = [astro.moon_times(52.52, 13.405, day) for day in days]
        # The moon rises about 50 minutes later every day: once a month a day has no moonrise.
        self.assertEqual(sum(rise is None for rise, _ in times), 1)
        self.assertEqual(sum(down is None for _, down in times), 1)


class NextCall(SkyTest):
    """The plugin asks to be called every ten minutes and right after midnight."""

    def test_ten_minutes_during_the_day(self) -> None:
        self.assertEqual(self.fetch()["next_s"], 600)

    def test_right_after_midnight(self) -> None:
        self.now = utc(2026, 11, 25, 22, 57)  # 23:57 in Berlin
        self.assertEqual(self.fetch()["next_s"], 185)

    def test_never_sooner_than_a_minute(self) -> None:
        self.now = utc(2026, 11, 25, 22, 59) + 50
        self.assertEqual(self.fetch()["next_s"], 60)

    def test_night_of_the_clock_change(self) -> None:
        self.now = utc(2026, 10, 24, 21, 55)  # 23:55 summer time, the 25th has 25 hours
        self.assertEqual(self.fetch()["next_s"], 305)
        self.now = utc(2026, 10, 25, 22, 55)  # 23:55 winter time on the long day
        result = self.fetch()
        self.assertEqual(result["next_s"], 305)
        self.assertEqual(result["data"]["date"], "2026-10-25")


class PhaseSearch(unittest.TestCase):
    """The hourly search for a phase."""

    def test_phases_follow_each_other_within_a_lunar_month(self) -> None:
        start: float = utc(2026, 1, 1)
        for _ in range(12):
            new = astro.next_phase(start, 0)
            full = astro.next_phase(new, 180)
            self.assertAlmostEqual(full - new, 14.77 * 86400, delta=1.5 * 86400)
            # Narrowed down to a minute, in which the phase angle moves 0.01 degrees.
            self.assertLess(astro.moon_phase_deg(new), 0.01)
            self.assertAlmostEqual(astro.moon_phase_deg(full), 180, delta=0.01)
            self.assertLess(astro.moon_phase_deg(full - 60), 180, "not reached a minute earlier")
            self.assertGreater(astro.moon_phase_deg(new - 60), 359)
            start = full

    def test_gives_up_instead_of_returning_nothing(self) -> None:
        never_there = mock.patch.object(astro, "moon_phase_deg", return_value=90.0)
        with never_there, self.assertRaisesRegex(ValueError, "not reached within 31 days"):
            astro.next_phase(0.0, 180)


if __name__ == "__main__":
    unittest.main()
