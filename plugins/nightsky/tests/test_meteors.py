"""Whether a shower is announced for a night: height of the radiant, moon, darkness, direction."""

from __future__ import annotations

import dataclasses
import unittest
from typing import Any

from frame_kit import astro

from plugins.nightsky import meteors, showers
from plugins.nightsky import night as nights
from plugins.nightsky.tests.support import (
    BERLIN,
    DAY_S,
    GEMINIDS_2026,
    GEMINIDS_2027,
    HOUR_S,
    ORDINARY,
    PERSEIDS_2026,
    PERSEIDS_2027,
    STOCKHOLM,
    SYDNEY,
    Place,
    night_at,
    sure,
    utc,
)

BY_KEY = {shower.key: shower for shower in showers.SHOWERS}
ETA_AQUARIIDS_2027 = utc(2027, 5, 6, 4)
QUADRANTIDS_2027 = utc(2027, 1, 3, 14)  # the peak falls into the end of the night in Europe
QUADRANTIDS_2026 = utc(2026, 1, 3, 14)  # the peak falls into the evening, the radiant is low
LYRIDS_2026 = utc(2026, 4, 22, 14)


def announced(place: Place, now: int) -> dict[str, Any] | None:
    """Return what the data part announces for the coming night at a place."""
    return meteors.best(night_at(place, now))


class Announced(unittest.TestCase):
    """The large showers are announced where and when they are worth it."""

    def test_perseids_in_a_moonless_night(self) -> None:
        night = night_at(BERLIN, PERSEIDS_2026)
        found = sure(meteors.best(night))
        self.assertEqual(found["shower"], "perseids")
        self.assertEqual(found["level"], "many")
        self.assertEqual((found["zenith_rate"], found["speed_km_s"]), (100, 59))
        self.assertEqual((found["active_from"], found["active_until"]), ("07-17", "08-24"))
        self.assertTrue(night.dark_from <= found["from"] < found["until"] <= night.dark_until)
        self.assertTrue(20 <= found["azimuth_deg"] <= 80, "the radiant stands in the north-east")
        self.assertTrue(30 <= found["altitude_deg"] <= 70)
        self.assertFalse(found["moonlit"])
        self.assertAlmostEqual(found["peak"], utc(2026, 8, 13, 2), delta=HOUR_S)

    def test_nights_beside_the_peak_promise_less(self) -> None:
        before = sure(announced(BERLIN, PERSEIDS_2026 - DAY_S))
        after = sure(announced(BERLIN, PERSEIDS_2026 + DAY_S))
        self.assertEqual((before["level"], after["level"]), ("some", "some"))
        self.assertIsNone(announced(BERLIN, PERSEIDS_2026 + 4 * DAY_S))

    def test_geminids_last_most_of_the_long_night(self) -> None:
        found = sure(announced(BERLIN, GEMINIDS_2026))
        self.assertEqual((found["shower"], found["level"]), ("geminids", "many"))
        self.assertGreater(found["until"] - found["from"], 6 * HOUR_S)

    def test_quadrantids_only_when_their_short_peak_meets_the_night(self) -> None:
        found = sure(announced(BERLIN, QUADRANTIDS_2027))
        self.assertEqual(found["shower"], "quadrantids")
        self.assertIsNone(announced(BERLIN, QUADRANTIDS_2026))

    def test_weak_showers_and_ordinary_nights_are_not_announced(self) -> None:
        self.assertIsNone(announced(BERLIN, ORDINARY))
        self.assertIsNone(announced(BERLIN, LYRIDS_2026), "18 an hour at best: too few from a town")

    def test_southern_hemisphere_has_its_own_showers(self) -> None:
        found = sure(announced(SYDNEY, ETA_AQUARIIDS_2027))
        self.assertEqual((found["shower"], found["level"]), ("eta_aquariids", "some"))
        self.assertTrue(45 <= found["azimuth_deg"] <= 135, "the radiant rises in the east")
        self.assertIsNone(
            announced(BERLIN, ETA_AQUARIIDS_2027 + 12 * HOUR_S), "too low in the north"
        )


class Dampened(unittest.TestCase):
    """What takes meteors away: the moon, a low radiant, twilight."""

    def test_full_moon_dampens(self) -> None:
        bright = night_at(BERLIN, GEMINIDS_2027)
        self.assertGreater(bright.moon_fraction, 0.95)
        dark = dataclasses.replace(bright, moon_fraction=0.0)  # the same night without its moon
        geminids = BY_KEY["geminids"]
        best_dark = max(meteors.rates(geminids, dark).values())
        best_bright = max(meteors.rates(geminids, bright).values())
        self.assertLess(best_bright, best_dark * 0.3)
        self.assertEqual(sure(meteors.best(dark))["level"], "many")
        found = sure(meteors.best(bright))
        self.assertEqual(found["level"], "some")
        self.assertTrue(found["moonlit"])

    def test_moon_takes_nothing_while_it_is_down(self) -> None:
        night = night_at(BERLIN, PERSEIDS_2027)
        shares = {round(meteors.moon_share(night, position), 2) for position in night.dark_steps}
        self.assertEqual(shares, {1.0, round(1 - 0.75 * night.moon_fraction, 2)})
        found = sure(meteors.best(night))
        moonset = night.moon_up()[0][1]
        self.assertGreaterEqual(
            found["from"], moonset - nights.STEP_S, "watching begins at moonset"
        )
        self.assertEqual((found["level"], found["moonlit"]), ("many", False))

    def test_radiant_below_the_horizon_gives_nothing(self) -> None:
        night = night_at(SYDNEY, PERSEIDS_2026)
        perseids = BY_KEY["perseids"]
        for position in night.dark_steps:
            height = astro.altitude_deg(night.times[position], SYDNEY["lat"], SYDNEY["lon"], 48, 58)
            self.assertLess(height, 0)
        self.assertEqual(set(meteors.rates(perseids, night).values()), {0.0})
        self.assertIsNone(meteors.best(night))

    def test_night_that_stays_in_twilight_shows_half(self) -> None:
        night = night_at(STOCKHOLM, PERSEIDS_2026)
        self.assertEqual(night.depth, nights.NAUTICAL)
        perseids = BY_KEY["perseids"]
        position = night.dark_steps[len(night.dark_steps) // 2]
        height = astro.altitude_deg(
            night.times[position], STOCKHOLM["lat"], STOCKHOLM["lon"], 48, 58
        )
        clear = showers.zenith_rate_at(perseids, night.times[position]) * astro._sin(height)
        self.assertAlmostEqual(meteors.rates(perseids, night)[position], clear * 0.25, delta=0.01)
        self.assertEqual(sure(meteors.best(night))["level"], "some")

    def test_rates_are_counted_for_the_dark_steps_only(self) -> None:
        night = night_at(BERLIN, PERSEIDS_2026)
        self.assertEqual(list(meteors.rates(BY_KEY["perseids"], night)), night.dark_steps)


class Levels(unittest.TestCase):
    """The coarse levels."""

    def test_levels_by_rate(self) -> None:
        for rate, level in ((0, None), (9.9, None), (10, "some"), (24.9, "some"), (25, "many"),
                            (59.9, "many"), (60, "plenty"), (500, "plenty")):  # fmt: skip
            with self.subTest(rate=rate):
                self.assertEqual(meteors.level_of(rate), level)


class Direction(unittest.TestCase):
    """The compass direction worked out from heights."""

    def setUp(self) -> None:
        self.lat, self.lon = BERLIN["lat"], BERLIN["lon"]
        self.day = [ORDINARY + minute * 60 for minute in range(24 * 60)]

    def heights(self, right_ascension: float, declination: float) -> list[float]:
        return [
            astro.altitude_deg(moment, self.lat, self.lon, right_ascension, declination)
            for moment in self.day
        ]

    def test_star_of_the_celestial_equator_rises_east_stands_south_and_sets_west(self) -> None:
        heights = self.heights(100, 0)
        highest = heights.index(max(heights))
        rising = next(i for i in range(1, len(heights)) if heights[i - 1] < 0 <= heights[i])
        setting = next(i for i in range(1, len(heights)) if heights[i - 1] >= 0 > heights[i])
        for position, direction in ((rising, 90), (highest, 180), (setting, 270)):
            with self.subTest(direction=direction):
                found = meteors.azimuth_deg(self.day[position], self.lat, self.lon, 100, 0)
                self.assertAlmostEqual(found, direction, delta=1.5)

    def test_point_near_the_pole_of_the_sky_stands_north(self) -> None:
        for moment in self.day[::180]:
            found = meteors.azimuth_deg(moment, self.lat, self.lon, 40, 89.5)
            self.assertLess(min(found, 360 - found), 1.5)

    def test_south_of_the_equator_the_highest_point_lies_north(self) -> None:
        heights = [astro.altitude_deg(moment, -33.87, 151.21, 100, 0) for moment in self.day]
        highest = self.day[heights.index(max(heights))]
        found = meteors.azimuth_deg(highest, -33.87, 151.21, 100, 0)
        self.assertLess(min(found, 360 - found), 1.5)

    def test_no_direction_at_the_pole_of_the_earth(self) -> None:
        self.assertEqual(meteors.azimuth_deg(ORDINARY, 90, 0, 100, 20), 0.0)

    def test_direction_stays_within_a_turn(self) -> None:
        for moment in self.day[::45]:
            self.assertTrue(0 <= meteors.azimuth_deg(moment, self.lat, self.lon, 48, 58) < 360)


if __name__ == "__main__":
    unittest.main()
