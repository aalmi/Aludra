"""Tests of what the data part of the plugin `weather` gives for the moving sky: wind, sun, moon."""

from __future__ import annotations

import unittest

from plugins.weather.tests import test_source as base


class Sky(base.SourceTest):
    """Wind, sun and moon for the picture of the sky."""

    def test_wind_is_optional(self) -> None:
        for speed, direction in ((None, None), ("strong", True), (-3, 400), (float("inf"), -1)):
            self.fake.forecast["current"]["wind_speed_10m"] = speed
            self.fake.forecast["current"]["wind_direction_10m"] = direction
            current = self.fetch()["data"]["current"]
            self.assertIsNone(current["wind_speed_kmh"])
            self.assertIsNone(current["wind_direction_deg"])
            self.assertEqual(current["code"], 3, "the weather itself is complete without wind")

    def test_wind_at_its_limits(self) -> None:
        self.fake.forecast["current"]["wind_speed_10m"] = 0
        self.fake.forecast["current"]["wind_direction_10m"] = 360
        current = self.fetch()["data"]["current"]
        self.assertEqual((current["wind_speed_kmh"], current["wind_direction_deg"]), (0.0, 360.0))

    def test_sun_and_moon_change_once_a_day(self) -> None:
        first = self.fetch()["data"]
        self.now = base.NOW + 6 * 3600  # 21:15, the same day
        self.assertEqual(self.fetch()["data"]["moon_phase_deg"], first["moon_phase_deg"])
        self.assertEqual(self.fetch()["data"]["sun"], first["sun"])
        self.now = base.NOW + 24 * 3600
        tomorrow = self.fetch()["data"]
        self.assertGreater(tomorrow["moon_phase_deg"], first["moon_phase_deg"] + 10)
        self.assertGreater(tomorrow["sun"]["rise"], first["sun"]["rise"] + 86000)

    def test_no_sun_in_the_polar_night(self) -> None:
        svalbard = {"name": "Longyearbyen", "lat": 78.2, "lon": 15.6}
        data = self.fetch(place=svalbard)["data"]
        self.assertIsNone(data["sun"])
        self.assertEqual(data["moon_phase_deg"], base.MOON_PHASE_DEG)


if __name__ == "__main__":
    unittest.main()
