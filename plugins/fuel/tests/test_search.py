"""The search for the favourite station, and the rule that the access key appears nowhere."""

from __future__ import annotations

import json
import traceback
import urllib.error
from typing import Any
from unittest import mock

from frame_kit import net

from plugins.fuel import nearby, source, tankerkoenig
from plugins.fuel.tests import support
from plugins.fuel.tests.support import KEY, LIST, entry, station_id

LOADING = {"setup": "search_loading"}


class SearchTest(support.FuelCase):
    """`search` offers the stations of the last fetch and never asks the source itself."""

    def labels(self, text: str, **settings: Any) -> list[str]:
        results = self.search(text, **settings)["results"]
        self.assertEqual(self.net.requests, [], "the search asks nobody")
        return [result["label"] for result in results]

    def test_results_come_nearest_first_with_brand_street_and_place(self) -> None:
        self.fetch()
        results = self.search("")["results"]
        self.assertEqual(len(results), 6)
        expected = {"value": station_id(1), "label": "NORDTANK, Beispielallee 12, Berlin"}
        self.assertEqual(results[0], expected)
        self.assertEqual(results[3]["label"], "Freie Tankstelle Lindenhof, Lindenhofweg 7, Berlin")

    def test_every_word_of_the_query_must_occur(self) -> None:
        self.fetch()
        self.assertEqual(
            self.labels("spree"),
            ["Spreetank, Musterdamm 3, Berlin", "Spreetank, Vorlagenring 101, Berlin"],
        )
        self.assertEqual(self.labels("  VORLAGEN spree "), ["Spreetank, Vorlagenring 101, Berlin"])
        for spelling in ("probestraße", "PROBESTRASSE"):
            self.assertEqual(self.labels(spelling), ["HAVEL OIL, Probestraße 45a, Berlin"])
        self.assertEqual(self.labels("x" * 500), [])

    def test_at_most_twelve_results(self) -> None:
        self.net.answer = support.listing([entry(number) for number in range(1, 40)])
        self.fetch()
        self.assertEqual(len(self.labels("beispiel")), 12)

    def test_station_without_brand_and_name_still_has_a_label(self) -> None:
        self.net.answer = support.listing([entry(1, brand="", name="", place="")])
        self.fetch()
        self.assertEqual(self.labels(""), ["Tankstelle, Musterweg 1"])
        station = {"brand": "", "name": "", "street": "", "place": "Berlin"}
        self.assertEqual(nearby.label(station, "fr"), "Station-service, Berlin")
        for language in ("xx", "../x", ""):
            # A language without a file, or none at all: in English.
            self.assertEqual(nearby.label(station, language), "Petrol station, Berlin")

    def test_before_the_first_fetch_there_is_nothing_to_search(self) -> None:
        self.assertEqual(self.search("spree"), LOADING)
        self.assertEqual(self.net.requests, [])

    def test_stations_of_another_place_or_radius_are_not_offered(self) -> None:
        self.fetch()
        self.assertEqual(self.search("spree", radius_km=6), LOADING)
        self.assertEqual(self.search("spree", place={"lat": 48.1, "lon": 11.6}), LOADING)
        self.assertEqual(len(self.labels("spree", fuel="diesel")), 2)

    def test_a_file_left_unfinished_is_written_over_and_nothing_else_stays(self) -> None:
        (self.files_dir / nearby.TEMPORARY_NAME).write_text("{", encoding="utf-8")
        self.fetch()
        names = {path.name for path in self.files_dir.iterdir()}
        self.assertNotIn(nearby.TEMPORARY_NAME, names)
        self.assertEqual({name for name in names if "stations" in name}, {nearby.FILE_NAME})
        self.assertEqual(len(self.labels("spree")), 2)

    def test_failed_fetch_keeps_what_was_remembered(self) -> None:
        data = self.fetch()["data"]
        self.net.answer = 500
        self.fetch(self.later(data, 600))
        self.assertEqual(len(self.labels("spree")), 2)

    def test_damaged_file_counts_as_nothing_remembered(self) -> None:
        self.fetch()
        file = self.files_dir / nearby.FILE_NAME
        document = json.loads(file.read_text(encoding="utf-8"))
        document["entries"] += [None, {"value": "../x", "label": "spree"}, {"value": station_id(9)}]
        file.write_text(json.dumps(document), encoding="utf-8")
        self.assertEqual(len(self.labels("spree")), 2)
        for content in ("", "[]", '{"entries": []}', "{"):
            file.write_text(content, encoding="utf-8")
            self.assertEqual(self.search("spree"), LOADING)

    def test_folder_that_cannot_be_written_only_costs_the_search(self) -> None:
        with mock.patch("builtins.print") as printed:
            result = source.fetch({**self.request(), "files_dir": "/nonexistent/fuel"})
        self.assertEqual(len(result["data"]["stations"]), 6)
        self.assertIn("not remembered", printed.call_args.args[0])

    def test_no_key_or_no_place(self) -> None:
        self.fetch()
        key_missing = "key"
        self.assertEqual(self.search("spree", key=""), {"setup": key_missing})
        place_missing = {"setup": "place"}
        self.assertEqual(self.search("spree", place=None), place_missing)

    def test_other_settings_have_no_search(self) -> None:
        with self.assertRaises(ValueError):
            self.search("spree", setting="fuel")


class KeySecrecyTest(support.FuelCase):
    """The access key is part of the address. No error may carry it out of the plugin."""

    def assert_error_without_key(self, failure: Any) -> None:
        self.net.answer = failure
        try:
            tankerkoenig.stations(52.52, 13.405, 5, KEY)
        except net.FetchError as error:
            text = traceback.format_exc() + repr(error) + str(error.args)
            self.assertNotIn(KEY, text)
            self.assertIsNone(error.__cause__)
            self.assertTrue(error.__suppress_context__)
        else:
            self.fail("the request did not raise")

    def test_errors_of_a_request_do_not_carry_the_address(self) -> None:
        address = f"{LIST}?lat=52.52&apikey={KEY}"
        self.assert_error_without_key(500)
        self.assert_error_without_key(urllib.error.URLError(f"cannot open {address}"))
        self.assert_error_without_key(ValueError(f"unknown url type: {address}"))
        self.assert_error_without_key(b"no JSON " + KEY.encode())

    def test_neither_data_nor_the_remembered_stations_hold_the_key(self) -> None:
        result = self.fetch()
        remembered = (self.files_dir / nearby.FILE_NAME).read_text(encoding="utf-8")
        self.assertNotIn(KEY, json.dumps(result) + remembered)
