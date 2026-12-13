"""Tests of `fetch` of the plugin `waste` with invented answers of an Abfall-Navi."""

from __future__ import annotations

import calendar
import json
import os
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from frame_kit import net

from plugins.waste import dates
from plugins.waste.tests.fake import BASE, DAY_S, NOW, FakeSource, WasteTest


class GoodCase(WasteTest):
    """The calendar answers."""

    def test_complete_shape_of_the_readme(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data"})
        self.assertEqual(
            result["data"],
            {
                "street": {"value": "1014", "label": "Musterstraße"},
                "collections": [
                    {"date": "2026-11-25", "kinds": [{"name": "Papier", "color": "#0A64C8"}]},
                    {"date": "2026-11-26", "kinds": [{"name": "Restmüll", "color": "#5A5A5A"}]},
                    {
                        "date": "2026-12-01",
                        "kinds": [
                            {"name": "Papier", "color": "#0A64C8"},
                            {"name": "Bioabfall", "color": "#7A4A1E"},
                        ],
                    },
                    {
                        "date": "2026-12-10",
                        "kinds": [
                            {"name": "Restmüll", "color": "#5A5A5A"},
                            {"name": "Gelber Sack", "color": "#8E8E93"},
                            {"name": None, "color": "#8E8E93"},
                        ],
                    },
                ],
                "fetched": NOW,
            },
        )
        self.assertIs(type(result["data"]["fetched"]), int)
        json.dumps(result["data"])

    def test_always_asks_for_kinds_and_dates(self) -> None:
        self.fetch()
        self.fetch()
        expected = [(BASE + "/fraktionen", 200_000), (BASE + "/strassen/1014/termine", 2_000_000)]
        streets = [(BASE + "/orte/101/strassen", 2_000_000)]
        self.assertEqual(self.fake.requests, streets + expected * 2, "the streets for a day")

    def test_all_requests_end_before_the_service_ends_the_run(self) -> None:
        # The service ends a run after 30 s and keeps nothing of it. A few seconds go to
        # starting the data part on the tablet.
        self.fetch()
        self.assertEqual(len(self.fake.timeouts), 3)
        self.assertLessEqual(sum(self.fake.timeouts), 25)

    def test_today_is_the_day_of_the_device(self) -> None:
        self.now = calendar.timegm((2026, 11, 25, 23, 30, 0))  # 00:30 on the 26th in Berlin
        self.assertEqual(self.fetch()["data"]["collections"][0]["date"], "2026-11-26")

    def test_all_dates_in_the_past_is_an_empty_list(self) -> None:
        self.now += 30 * DAY_S
        self.assertEqual(self.fetch()["data"]["collections"], [])

    def test_at_most_sixty_days(self) -> None:
        self.fake.answers["/termine"] = [
            {"datum": f"2027-{month:02d}-{day:02d}", "bezirk": {"fraktionId": 1}}
            for month in (1, 3, 5)
            for day in range(1, 32)
        ]
        collections = self.fetch()["data"]["collections"]
        self.assertEqual(len(collections), 60)
        self.assertEqual(collections[0]["date"], "2027-01-01")
        self.assertEqual(collections[-1]["date"], "2027-03-29")

    def test_environment_replaces_address_and_town(self) -> None:
        os.environ["ALUDRA_WASTE"] = "http://127.0.0.1:9/abfall/"
        os.environ["ALUDRA_WASTE_TOWN"] = "55"
        self.assertIn("data", self.fetch(provider="", town=None))
        self.assertEqual(
            self.fake.urls()[:2],
            ["http://127.0.0.1:9/abfall/orte/55/strassen", "http://127.0.0.1:9/abfall/fraktionen"],
        )


class Setup(WasteTest):
    """What is missing is said in the order provider, town, street. Nothing is fetched."""

    def tearDown(self) -> None:
        self.assertEqual(self.fake.requests, [])

    def test_no_provider(self) -> None:
        sentence = {"setup": "provider"}
        self.assertEqual(self.fetch(provider="", town=None, street=None), sentence)
        self.assertEqual(self.search("town", "mus", provider=""), sentence)
        self.assertEqual(self.search("street", "mus", provider=""), sentence)

    def test_provider_that_cannot_be_a_host_name(self) -> None:
        for provider in ("Muster", "a.example.org/x", "a" * 25, None, 7):
            self.assertEqual(
                self.fetch(provider=provider),
                {"setup": "provider"},
            )

    def test_no_town(self) -> None:
        sentence = {"setup": "town"}
        self.assertEqual(self.fetch(town=None, street=None), sentence)
        self.assertEqual(self.search("street", "mus", town=None), sentence)
        self.assertEqual(self.fetch(town={"value": "../1", "label": "x"}), sentence)

    def test_no_street(self) -> None:
        sentence = {"setup": "street"}
        self.assertEqual(self.fetch(street=None), sentence)
        for street in ({"value": "12/../3", "label": "x"}, {"label": "x"}, "1014", {"value": 1014}):
            self.assertEqual(self.fetch(street=street), sentence)

    def test_every_key_has_its_sentence_in_the_description(self) -> None:
        description = Path(__file__).parent.parent / "plugin.json"
        messages = json.loads(description.read_text(encoding="utf-8"))["messages"]
        self.assertEqual(set(messages), {"provider", "town", "street"})
        for texts in messages.values():
            self.assertEqual(set(texts), {"de", "en", "es", "it", "fr", "ar"})

    def test_town_from_the_environment_must_be_an_id(self) -> None:
        os.environ["ALUDRA_WASTE_TOWN"] = "1/../2"
        self.assertEqual(self.fetch(), {"setup": "town"})


class StreetOfTheTown(WasteTest):
    """The street is checked against the streets of the chosen town."""

    def test_street_of_another_town_is_chosen_anew(self) -> None:
        # The town was changed and the street of the old one kept: its dates are not shown.
        self.fake.answers["/strassen"] = [{"id": 2001, "name": "Lindenallee"}]
        result = self.fetch(town={"value": "102", "label": "Nachbarort"})
        self.assertEqual(result, {"setup": "street"})
        self.assertFalse(any(url.endswith("/termine") for url in self.fake.urls()))

    def test_streets_are_asked_once_a_day(self) -> None:
        self.fetch()
        self.now += DAY_S - 60
        self.fetch()
        self.now += 120
        self.fetch()
        streets = [url for url in self.fake.urls() if url.endswith("/orte/101/strassen")]
        self.assertEqual(len(streets), 2)

    def test_a_town_without_streets_is_a_fault_of_the_source(self) -> None:
        self.fake.answers["/strassen"] = []
        with self.assertRaisesRegex(ValueError, "no streets"):
            self.fetch()

    def test_streets_that_cannot_be_fetched_keep_the_last_data(self) -> None:
        self.fake.answers["/strassen"] = net.FetchError("no network", offline=True)
        with self.assertRaises(net.FetchError):
            self.fetch()


class FailingSource(WasteTest):
    """Every failure is an exception: the service keeps the last data."""

    def test_no_network(self) -> None:
        self.fake.answers["/fraktionen"] = net.FetchError("no network", offline=True)
        with self.assertRaises(net.FetchError):
            self.fetch()

    def test_dates_refused(self) -> None:
        error = net.FetchError("broken", status=500)
        self.fake.answers["/termine"] = error
        with self.assertRaises(net.FetchError):
            self.fetch()

    def test_html_instead_of_json(self) -> None:
        self.fake.answers["/termine"] = net.FetchError("no JSON")
        with self.assertRaises(net.FetchError):
            self.fetch()

    def test_no_dates_at_all(self) -> None:
        for answer in ([], [{"datum": "soon"}], [None, 5]):
            self.fake.answers["/termine"] = answer
            with self.assertRaisesRegex(ValueError, "no collection dates"):
                self.fetch()

    def test_answers_that_are_no_lists(self) -> None:
        for end in ("/fraktionen", "/termine"):
            fake = FakeSource()
            fake.answers[end] = {"error": "not found"}
            with mock.patch.object(net, "get_json", fake.get_json), self.assertRaises(ValueError):
                self.fetch()
        self.fake.answers["/strassen"] = "text"
        with self.assertRaises(ValueError):
            self.search("street", "", town={"value": "102", "label": "Nachbarort"})


class OddAnswers(WasteTest):
    """Wrong values cost their entry, not the whole result."""

    def kinds_of(self, *kinds: Any) -> list[dict[str, Any]]:
        self.fake.answers["/fraktionen"] = list(kinds)
        self.fake.answers["/termine"] = [
            {"datum": "2026-12-01", "bezirk": {"fraktionId": number}} for number in range(1, 9)
        ]
        result: list[dict[str, Any]] = self.fetch()["data"]["collections"][0]["kinds"]
        return result

    def test_names_are_cleaned_and_limited(self) -> None:
        kinds = self.kinds_of(
            {"id": 1, "name": "  Restmüll 14 wö"},
            {"id": 2, "name": "Bio 2wö."},
            {"id": 3, "name": "x" * 500},
            {"id": 4, "name": "4 wö."},
            {"id": 5, "name": 17},
            {"id": "6", "name": "Glas"},
        )
        names = [kind["name"] for kind in kinds]
        self.assertEqual(names, ["Restmüll", "Bio", "x" * dates.MAX_NAME_LENGTH, None, "Glas"])

    def test_colours_are_checked(self) -> None:
        kinds = self.kinds_of(
            {"id": 1, "name": "a", "farbeRgb": "12ab9F"},
            {"id": 2, "name": "b", "farbeRgb": "red"},
            {"id": 3, "name": "c", "farbeRgb": "1234567"},
            {"id": 4, "name": "d", "farbeRgb": 123456},
            {"id": 5, "name": "e"},
        )
        self.assertEqual([kind["name"] for kind in kinds], ["a", "b", "c", "d", "e", None])
        self.assertEqual([kind["color"] for kind in kinds], ["#12ab9F"] + ["#8E8E93"] * 5)

    def test_odd_kinds_are_left_out(self) -> None:
        kinds = self.kinds_of("text", {"name": "no id"}, {"id": True, "name": "x"}, {"id": 2.5})
        self.assertEqual(kinds, [{"name": None, "color": "#8E8E93"}])

    def test_odd_dates_are_left_out(self) -> None:
        good = {"datum": "2026-12-24", "bezirk": {"fraktionId": 2}}
        self.fake.answers["/termine"] = [
            {"datum": "2026-02-30", "bezirk": {"fraktionId": 1}},
            {"datum": 20261201, "bezirk": {"fraktionId": 1}},
            {"datum": "2026-12-01"},
            {"datum": "2026-12-01", "bezirk": {"fraktionId": None}},
            {"datum": "2026-12-01", "bezirk": 1},
            "2026-12-01",
            good,
        ]
        self.assertEqual(
            self.fetch()["data"]["collections"],
            [{"date": "2026-12-24", "kinds": [{"name": "Papier", "color": "#0A64C8"}]}],
        )

    def test_street_label_is_limited(self) -> None:
        self.fake.answers["/strassen"] = [{"id": 7, "name": "Weg"}]
        street = self.fetch(street={"value": "7", "label": "y" * 999})["data"]["street"]
        self.assertEqual(street, {"value": "7", "label": "y" * 200})
        self.assertEqual(self.fetch(street={"value": "7"})["data"]["street"]["label"], "")


if __name__ == "__main__":
    unittest.main()
