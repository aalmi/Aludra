"""Whether a plugin runs where the frame stands (frame_service/plugins/availability.py)."""

from __future__ import annotations

import unittest

from service.frame_service.plugins.availability import availability, in_area, misfit
from service.tests.plugin_support import BERLIN, parsed

GERMANY = [47.2, 5.8, 55.1, 15.1]
# Across the date line: from New Zealand to the Chatham Islands.
DATE_LINE = [-48, 165, -33, -175]
WELLINGTON = {"name": "Wellington", "lat": -41.29, "lon": 174.78}
CHATHAM = {"name": "Chatham", "lat": -43.95, "lon": -176.56}


class AvailabilityTest(unittest.TestCase):
    """Country first, then the area. Without a place only the country counts."""

    def test_country(self) -> None:
        german = parsed(regions=["DE", "AT"])
        self.assertEqual(availability(german, "DE", BERLIN), "local")
        self.assertEqual(availability(german, "AT", None), "local")
        self.assertEqual(availability(german, "FR", BERLIN), "elsewhere")
        self.assertEqual(misfit(german, "FR", BERLIN), "country")
        self.assertEqual(availability(parsed(), "FR", None), "worldwide")
        self.assertIsNone(misfit(parsed(), "FR", None))

    def test_area(self) -> None:
        regional = parsed(area=GERMANY)
        self.assertEqual(availability(regional, "FR", BERLIN), "worldwide")
        self.assertEqual(availability(regional, "DE", WELLINGTON), "elsewhere")
        self.assertEqual(misfit(regional, "DE", WELLINGTON), "area")
        local = parsed(regions=["DE"], area=GERMANY)
        self.assertEqual(availability(local, "DE", BERLIN), "local")
        self.assertEqual(misfit(local, "DE", WELLINGTON), "area")

    def test_the_country_is_named_before_the_area(self) -> None:
        self.assertEqual(misfit(parsed(regions=["DE"], area=GERMANY), "FR", WELLINGTON), "country")

    def test_without_a_place_only_the_country_counts(self) -> None:
        self.assertEqual(availability(parsed(area=GERMANY), "NZ", None), "worldwide")
        self.assertEqual(availability(parsed(regions=["DE"], area=GERMANY), "DE", None), "local")
        self.assertEqual(
            availability(parsed(regions=["DE"], area=GERMANY), "FR", None), "elsewhere"
        )

    def test_the_edges_belong_to_the_area(self) -> None:
        area = (47.0, 5.0, 55.0, 15.0)
        for latitude, longitude in ((47.0, 5.0), (55.0, 15.0), (47.0, 15.0), (55.0, 5.0)):
            self.assertTrue(in_area(area, latitude, longitude), (latitude, longitude))
        for latitude, longitude in ((46.99, 10.0), (55.01, 10.0), (50.0, 4.99), (50.0, 15.01)):
            self.assertFalse(in_area(area, latitude, longitude), (latitude, longitude))

    def test_across_the_date_line(self) -> None:
        across = parsed(area=DATE_LINE)
        self.assertEqual(availability(across, "NZ", WELLINGTON), "worldwide")
        self.assertEqual(availability(across, "NZ", CHATHAM), "worldwide")
        self.assertEqual(availability(across, "DE", BERLIN), "elsewhere")
        edges = (-48.0, 165.0, -33.0, -175.0)
        for longitude in (165.0, 180.0, -180.0, -175.0):
            self.assertTrue(in_area(edges, -40.0, longitude), longitude)
        for longitude in (164.99, 0.0, -174.99):
            self.assertFalse(in_area(edges, -40.0, longitude), longitude)


if __name__ == "__main__":
    unittest.main()
