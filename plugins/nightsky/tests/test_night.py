"""The coming night at a place: darkness, dusk and dawn, the moon, and which night is meant."""

from __future__ import annotations

import datetime
import unittest

from frame_kit import astro

from plugins.nightsky import night as nights
from plugins.nightsky.tests.support import (
    BERLIN,
    DAY_S,
    HOUR_S,
    ORDINARY,
    SYDNEY,
    TROMSO,
    Place,
    maybe_night_at,
    night_at,
    sure,
    utc,
)

MINUTE_S = 60
LONGYEARBYEN: Place = {"name": "Longyearbyen", "lat": 78.22, "lon": 15.65}
NEAR_THE_POLE: Place = {"name": "Nordpol", "lat": 89.5, "lon": 0.0}
MIDSUMMER = utc(2026, 6, 21, 13)
MIDWINTER = utc(2026, 12, 21, 13)


class Darkness(unittest.TestCase):
    """When it gets dark, how dark, and where it does not."""

    def test_november_night_in_berlin_is_fully_dark(self) -> None:
        night = night_at(BERLIN, ORDINARY)
        self.assertEqual(night.depth, nights.ASTRONOMICAL)
        day = datetime.date(2026, 11, 26)
        lat, lon, deep = BERLIN["lat"], BERLIN["lon"], astro.ASTRONOMICAL_DEG
        sunset = sure(astro.sun_times(lat, lon, day))
        dusk = sure(astro.sun_times(lat, lon, day, deep))
        dawn = sure(astro.sun_times(lat, lon, day + datetime.timedelta(days=1), deep))
        # Sunset is counted without the refraction the kit's rise and set include.
        self.assertAlmostEqual(sure(night.sunset), sunset[1], delta=3 * MINUTE_S)
        self.assertAlmostEqual(night.dark_from, dusk[1], delta=3 * MINUTE_S)
        self.assertAlmostEqual(night.dark_until, dawn[0], delta=3 * MINUTE_S)
        self.assertLess(sure(night.sunset), night.dark_from)
        self.assertLess(night.dark_until, sure(night.sunrise))

    def test_midsummer_night_in_berlin_only_reaches_nautical_darkness(self) -> None:
        night = night_at(BERLIN, MIDSUMMER)
        self.assertEqual(night.depth, nights.NAUTICAL)
        self.assertLess(night.dark_until - night.dark_from, 4 * HOUR_S)
        at_darkest = min(night.sun)
        self.assertTrue(astro.ASTRONOMICAL_DEG < at_darkest < astro.NAUTICAL_DEG)

    def test_midsummer_in_the_far_north_has_no_night(self) -> None:
        self.assertIsNone(maybe_night_at(TROMSO, MIDSUMMER))
        self.assertIsNone(maybe_night_at(TROMSO, MIDSUMMER + 10 * HOUR_S))
        self.assertIsNone(maybe_night_at(LONGYEARBYEN, MIDSUMMER))

    def test_polar_night_is_dark_without_sunset_and_sunrise(self) -> None:
        night = night_at(LONGYEARBYEN, MIDWINTER)
        self.assertEqual(night.depth, nights.ASTRONOMICAL)
        self.assertIsNone(night.sunset)
        self.assertIsNone(night.sunrise)
        self.assertGreater(night.dark_until - night.dark_from, 12 * HOUR_S)

    def test_near_the_pole_the_winter_is_dark_from_noon_to_noon(self) -> None:
        night = night_at(NEAR_THE_POLE, MIDWINTER)
        self.assertEqual((night.dark_from, night.dark_until), (night.times[0], night.times[-1]))
        self.assertEqual(len(night.dark_steps), len(night.times))

    def test_southern_hemisphere_has_its_long_nights_in_june(self) -> None:
        winter, summer = night_at(SYDNEY, MIDSUMMER), night_at(SYDNEY, MIDWINTER)
        self.assertEqual((winter.depth, summer.depth), (nights.ASTRONOMICAL, nights.ASTRONOMICAL))
        self.assertGreater(winter.dark_until - winter.dark_from, 10 * HOUR_S)
        self.assertLess(summer.dark_until - summer.dark_from, 7 * HOUR_S)

    def test_dark_steps_lie_in_the_darkness(self) -> None:
        night = night_at(BERLIN, ORDINARY)
        for position in night.dark_steps:
            self.assertLess(night.sun[position], astro.ASTRONOMICAL_DEG + 0.2)
        self.assertEqual(len(night.times), 145)
        self.assertEqual(night.times[1] - night.times[0], nights.STEP_S)


class WhichNight(unittest.TestCase):
    """The coming night is the one that runs or begins next."""

    def test_afternoon_evening_and_small_hours_mean_the_same_night(self) -> None:
        afternoon = night_at(BERLIN, ORDINARY)
        for later_h in (4, 8, 13):  # 19:00, 23:00, 4:00 in Berlin
            with self.subTest(later_h=later_h):
                self.assertEqual(night_at(BERLIN, ORDINARY + later_h * HOUR_S), afternoon)

    def test_after_dawn_the_next_night_is_meant(self) -> None:
        tonight = night_at(BERLIN, ORDINARY)
        morning = night_at(BERLIN, tonight.dark_until + 60)
        self.assertEqual(morning.times[0], tonight.times[0] + DAY_S)
        self.assertEqual(night_at(BERLIN, utc(2026, 11, 26, 8)), tonight)

    def test_night_begins_at_the_highest_point_of_the_sun(self) -> None:
        noon = nights.noon_before(BERLIN["lon"], ORDINARY)
        self.assertTrue(ORDINARY - DAY_S < noon <= ORDINARY)
        heights = [
            astro.sun_altitude_deg(noon + off_s, BERLIN["lat"], BERLIN["lon"])
            for off_s in (-HOUR_S, 0, HOUR_S)
        ]
        self.assertEqual(max(heights), heights[1])
        self.assertEqual(nights.noon_before(BERLIN["lon"], noon), noon)

    def test_place_across_the_date_line_from_greenwich(self) -> None:
        afternoon = utc(2026, 11, 26, 3)  # 14:00 in Sydney
        night = night_at(SYDNEY, afternoon)
        self.assertTrue(afternoon < night.dark_from < night.dark_until < afternoon + DAY_S)


class Described(unittest.TestCase):
    """The night as `data` holds it."""

    def test_fields_of_data(self) -> None:
        night = night_at(BERLIN, ORDINARY)
        found = night.described()
        self.assertEqual(
            list(found),
            ["sunset", "sunrise", "dark_from", "dark_until", "depth", "show_from", "moon"],
        )
        self.assertEqual(found["show_from"], night.times[0] + 2 * HOUR_S)
        self.assertEqual(found["depth"], "astronomical")
        self.assertEqual(found["moon"]["illuminated_percent"], 92)

    def test_moon_is_named_while_it_is_up_between_dusk_and_dawn(self) -> None:
        night = night_at(BERLIN, ORDINARY)
        rise, _ = astro.moon_times(BERLIN["lat"], BERLIN["lon"], datetime.date(2026, 11, 26))
        spans = night.moon_up()
        self.assertEqual(len(spans), 1)
        self.assertAlmostEqual(spans[0][0], sure(rise), delta=3 * MINUTE_S)
        self.assertEqual(spans[0][1], night.sunrise, "up until dawn: cut at sunrise")

    def test_moon_that_stays_down_gives_no_span(self) -> None:
        # New moon on 12 August 2026: the moon rises and sets with the sun.
        night = night_at(BERLIN, utc(2026, 8, 12, 13))
        self.assertLess(night.moon_fraction, 0.02)
        for begin, end in night.moon_up():
            self.assertLess(end - begin, HOUR_S)


if __name__ == "__main__":
    unittest.main()
