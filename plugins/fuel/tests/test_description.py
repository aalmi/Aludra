"""The description of the plugin keeps what the terms of the source and the README promise."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from plugins.fuel import source, tankerkoenig

PLUGIN = Path(__file__).parent.parent
SMALLEST_PAUSE_OF_THE_TERMS_S = 300


class DescriptionTest(unittest.TestCase):
    """`plugin.json` and the data part agree."""

    def setUp(self) -> None:
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.description: dict[str, Any] = description
        self.settings = {setting["key"]: setting for setting in description["settings"]}

    def test_only_germany_the_place_and_the_one_host(self) -> None:
        self.assertEqual(self.description["regions"], ["DE"])
        self.assertEqual(self.description["uses"], ["place", "language"])
        self.assertEqual(self.description["network"], ["creativecommons.tankerkoenig.de"])
        self.assertTrue(
            tankerkoenig.BASE_URL.startswith("https://creativecommons.tankerkoenig.de/")
        )

    def test_pause_between_requests_respects_the_terms(self) -> None:
        self.assertEqual(self.description["interval_s"], source.REFRESH_S)
        self.assertGreaterEqual(
            source.REFRESH_S - source.DUE_MARGIN_S, SMALLEST_PAUSE_OF_THE_TERMS_S
        )
        self.assertGreaterEqual(self.description["min_gap_s"], 60)
        self.assertGreater(source.JITTER_S, 0)

    def test_what_only_concerns_the_display_causes_no_request(self) -> None:
        display_only = {
            key for key, setting in self.settings.items() if setting.get("display_only")
        }
        self.assertEqual(display_only, {"fuel", "sort", "favourite"})

    def test_fuels_of_the_setting_are_the_fuels_of_the_data(self) -> None:
        offered = [option["value"] for option in self.settings["fuel"]["options"]]
        self.assertEqual(tuple(offered), tankerkoenig.FUELS)

    def test_radius_stays_within_what_the_source_accepts(self) -> None:
        radius = self.settings["radius_km"]
        bounds = (radius["min"], radius["max"], radius["default"])
        expected = (source.MIN_RADIUS_KM, tankerkoenig.MAX_RADIUS_KM, source.DEFAULT_RADIUS_KM)
        self.assertEqual(bounds, expected)

    def test_key_is_secret_and_says_where_to_get_it(self) -> None:
        key = self.settings["key"]
        self.assertEqual(key["type"], "secret")
        self.assertIn("onboarding.tankerkoenig.de", key["hint"]["de"])

    def test_favourite_accepts_exactly_the_ids_of_the_source(self) -> None:
        self.assertEqual(self.settings["favourite"]["pattern"], tankerkoenig.STATION_ID.pattern)
