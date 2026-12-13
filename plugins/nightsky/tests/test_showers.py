"""The table of the meteor showers and the peaks found from the longitude of the sun."""

from __future__ import annotations

import datetime
import unittest

from plugins.nightsky import showers
from plugins.nightsky.tests.support import DAY_S, HOUR_S, utc

BY_KEY = {shower.key: shower for shower in showers.SHOWERS}
YEARS = range(2025, 2036)
# Peaks as astronomical calendars announced them for 2025 (README.md), in UTC.
ANNOUNCED = {
    "quadrantids": utc(2025, 1, 3, 15),
    "perseids": utc(2025, 8, 12, 20),
    "geminids": utc(2025, 12, 14, 8),
}


def day_of(seconds: float) -> datetime.date:
    """Return the day of UTC a moment lies in."""
    return datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).date()


def peak_in(shower: showers.Shower, year: int) -> float:
    """Return the peak of a shower in the year its time of activity ends in."""
    return showers.peak_near(shower, utc(year, int(shower.active[1][:2]), 1))


class Table(unittest.TestCase):
    """The table holds the ten showers with plausible values."""

    def test_ten_showers_with_distinct_names(self) -> None:
        self.assertEqual(len(showers.SHOWERS), 10)
        self.assertEqual(len(BY_KEY), 10)

    def test_values_lie_in_their_ranges(self) -> None:
        for shower in showers.SHOWERS:
            with self.subTest(shower.key):
                self.assertTrue(0 <= shower.peak_longitude_deg < 360)
                self.assertTrue(0 <= shower.right_ascension_deg < 360)
                self.assertTrue(-90 <= shower.declination_deg <= 90)
                self.assertTrue(1 <= shower.zenith_rate <= 200)
                # Nothing bound to the sun enters slower than 11 or faster than 73 km/s.
                self.assertTrue(11 <= shower.speed_km_s <= 73)
                self.assertGreater(shower.fade_per_deg, 0)


class Peaks(unittest.TestCase):
    """A peak is the moment the sun reaches the longitude of the table."""

    def test_every_peak_lies_in_the_time_of_activity_in_every_year(self) -> None:
        for shower in showers.SHOWERS:
            for year in YEARS:
                with self.subTest(shower.key, year=year):
                    self.assertTrue(showers.is_active(shower, day_of(peak_in(shower, year))))

    def test_sun_stands_at_the_longitude_of_the_table_then(self) -> None:
        for shower in showers.SHOWERS:
            with self.subTest(shower.key):
                peak = peak_in(shower, 2027)
                self.assertAlmostEqual(showers._off_peak_deg(shower, peak), 0, delta=0.001)
                self.assertLess(showers._off_peak_deg(shower, peak - HOUR_S), 0)

    def test_peaks_match_the_ones_announced_for_2025(self) -> None:
        for key, announced in ANNOUNCED.items():
            with self.subTest(key):
                self.assertAlmostEqual(peak_in(BY_KEY[key], 2025), announced, delta=HOUR_S)

    def test_peak_comes_six_hours_later_each_year_and_jumps_back_with_a_leap_day(self) -> None:
        perseids = BY_KEY["perseids"]
        peaks = {year: peak_in(perseids, year) for year in YEARS}
        for year in YEARS[:-1]:
            with self.subTest(year=year):
                days = 366 if year + 1 in (2028, 2032) else 365
                later_s = peaks[year + 1] - peaks[year] - days * DAY_S
                expected_s = 6.15 * HOUR_S - (days - 365) * DAY_S
                self.assertAlmostEqual(later_s, expected_s, delta=0.5 * HOUR_S)
        self.assertEqual(
            {str(day_of(peak)) for year, peak in peaks.items() if year <= 2028},
            {"2025-08-12", "2026-08-13", "2027-08-13", "2028-08-12"},
        )

    def test_search_finds_the_closest_peak_from_anywhere_in_the_year(self) -> None:
        geminids = BY_KEY["geminids"]
        peak = peak_in(geminids, 2026)
        for days_off in (-180, -30, -1, 0, 1, 30, 180):
            with self.subTest(days_off=days_off):
                found = showers.peak_near(geminids, peak + days_off * DAY_S)
                self.assertAlmostEqual(found, peak, delta=120)

    def test_next_peak_is_the_one_not_over_yet(self) -> None:
        geminids = BY_KEY["geminids"]
        peak = peak_in(geminids, 2026)
        self.assertAlmostEqual(showers.next_peak(geminids, peak - 600), peak, delta=60)
        after = showers.next_peak(geminids, peak + 600)
        self.assertEqual(str(day_of(after)), "2027-12-14")


class Activity(unittest.TestCase):
    """The time of activity, also across New Year, and how the rate fades off the peak."""

    def test_time_of_activity_within_a_year(self) -> None:
        perseids = BY_KEY["perseids"]
        for month, day, active in ((7, 16, False), (7, 17, True), (8, 24, True), (8, 25, False)):
            with self.subTest(month=month, day=day):
                self.assertEqual(
                    showers.is_active(perseids, datetime.date(2026, month, day)), active
                )

    def test_time_of_activity_across_new_year(self) -> None:
        quadrantids = BY_KEY["quadrantids"]
        for day, active in (
            (datetime.date(2026, 12, 27), False),
            (datetime.date(2026, 12, 28), True),
            (datetime.date(2027, 1, 12), True),
            (datetime.date(2027, 1, 13), False),
            (datetime.date(2027, 6, 1), False),
        ):
            with self.subTest(str(day)):
                self.assertEqual(showers.is_active(quadrantids, day), active)

    def test_rate_is_the_one_of_the_table_at_the_peak_and_fades_on_both_sides(self) -> None:
        perseids = BY_KEY["perseids"]
        peak = peak_in(perseids, 2026)
        self.assertAlmostEqual(showers.zenith_rate_at(perseids, peak), 100, delta=0.1)
        for off_s in (-DAY_S, DAY_S):
            self.assertAlmostEqual(showers.zenith_rate_at(perseids, peak + off_s), 46, delta=3)

    def test_a_sharp_peak_is_gone_within_half_a_day(self) -> None:
        quadrantids = BY_KEY["quadrantids"]
        peak = peak_in(quadrantids, 2027)
        self.assertLess(showers.zenith_rate_at(quadrantids, peak + DAY_S / 2), 8)


class Upcoming(unittest.TestCase):
    """The list "next" of the large view."""

    def test_next_peaks_in_order_of_time(self) -> None:
        found = showers.upcoming(utc(2026, 11, 26, 14), 4)
        self.assertEqual(
            [entry["shower"] for entry in found], ["geminids", "ursids", "quadrantids", "lyrids"]
        )
        self.assertEqual(
            found[0], {"shower": "geminids", "peak": found[0]["peak"], "zenith_rate": 150}
        )
        self.assertEqual(
            [str(day_of(entry["peak"])) for entry in found][:3],
            ["2026-12-14", "2026-12-22", "2027-01-04"],
        )
        self.assertTrue(all(isinstance(entry["peak"], int) for entry in found))

    def test_list_is_as_long_as_asked(self) -> None:
        self.assertEqual(len(showers.upcoming(utc(2026, 6, 1), 2)), 2)
        self.assertEqual(len(showers.upcoming(utc(2026, 6, 1), 20)), 10)


if __name__ == "__main__":
    unittest.main()
