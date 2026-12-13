"""The news plugin as the service sees it: shape of the data and the sources that are due."""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Collection
from typing import Any
from unittest import mock

from plugins.news import catalog, pictures, source, state
from plugins.news.tests import support
from plugins.news.tests.support import BBC, ECONOMY, FRANCE24, HEISE, HOME, SECTIONS
from tests.lib import plugin_testing

ITEM_TYPES: dict[str, tuple[type, ...]] = {
    "title": (str,),
    "topline": (str, type(None)),
    "text": (str, type(None)),
    "source": (str,),
    "site": (str,),
    "feed": (str,),
    "url": (str, type(None)),
    "published": (int, type(None)),
    "attribution": (str, type(None)),
    "text_only": (bool,),
    "fetched": (int,),
    "credit": (str, type(None)),
    "breaking": (bool,),
    "language": (str,),
    "image": (str, type(None)),
    "image_large": (str, type(None)),
    "image_aspect": (float, type(None)),
    "image_large_aspect": (float, type(None)),
    "image_url": (str, type(None)),
    "image_large_url": (str, type(None)),
}
FILE_REFERENCE = re.compile(r"file:[0-9a-f]{16}\.jpg")
ALL_SOURCES = len(support.ALL_SOURCES)
SECTION_ADDRESSES = [SECTIONS + f"ressort={name}" for name in ("sport", "ausland", "wissen")]
IN_CATALOG_ORDER = [HOME, ECONOMY, *SECTION_ADDRESSES, HEISE, BBC, FRANCE24]


class ShapeTest(support.NewsCase):
    """`data` has exactly the fields and types of the README."""

    def test_complete_shape(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data", "next_s", "links"})
        data = result["data"]
        self.assertEqual(set(data), {"categories", "offered", "fetched"})
        self.assertEqual(data["offered"], [key for key in source.CATEGORIES if key != "regional"])
        self.assertEqual(tuple(data["categories"]), source.CATEGORIES)
        self.assertEqual(tuple(data["fetched"]), support.ALL_SOURCES)
        for source_id, time_fetched in data["fetched"].items():
            self.assertEqual(time_fetched, support.now(), source_id)
        for category, items in data["categories"].items():
            self.assertEqual(bool(items), category != "regional", category)
            for item in items:
                self.assert_item(item)
        json.dumps(result)

    def assert_item(self, item: dict[str, Any]) -> None:
        self.assertEqual(set(item), set(ITEM_TYPES))
        for key, types in ITEM_TYPES.items():
            self.assertIsInstance(item[key], types, key)
        known = catalog.by_id()[item["feed"]]
        # The name and the address of the source go with every item (docs/data-sources.md).
        self.assertEqual((item["source"], item["site"]), (known.operator.name, known.site))
        self.assertEqual(item["language"], known.language)
        # Of the old sources only tagesschau and BBC Arabic bring pictures (08.12.2026).
        self.assertEqual(item["text_only"], not known.operator.pictures, item["feed"])
        if item["text_only"]:
            self.assertEqual((item["image"], item["image_url"]), (None, None))
            return
        self.assertRegex(item["image"], FILE_REFERENCE)
        self.assertTrue((self.files_dir / item["image"][5:]).is_file())
        self.assertTrue(item["image_url"].startswith("https://"))
        self.assertTrue(item["url"] is None or item["url"].startswith("https://"))

    def test_item_of_tagesschau(self) -> None:
        first = self.data()["categories"]["headlines"][0]
        large = first.pop("image_large")
        self.assertRegex(large, FILE_REFERENCE)
        picture = "https://images.tagesschau.de/image/beispiel-0001/AAAAbeispiel/"
        self.assertEqual(
            first,
            {
                "title": "Stadtbibliothek öffnet künftig auch am Sonntag",
                "topline": "Nach dem Probejahr",
                "text": "Der Lesesaal der Beispielstädter Bibliothek bleibt nach einem "
                "Probejahr an allen sieben Tagen geöffnet.",
                "source": "tagesschau",
                "site": "tagesschau.de",
                "feed": "tagesschau-headlines",
                "url": "https://www.tagesschau.de/inland/gesellschaft/"
                "beispiel-bibliothek-sonntag-100.html",
                "published": 1782284493,  # 2026-06-24T09:01:33.706+02:00
                "attribution": None,
                "text_only": False,
                "fetched": support.now(),
                "credit": "Beispielagentur",
                "breaking": False,
                "language": "de",
                "image": "file:" + pictures.file_name(first["image_url"]),
                "image_aspect": 1.3333,  # the stand-in picture of support.JPEG
                "image_large_aspect": 1.3333,
                "image_url": picture + "AAAA0640/16x9-640.jpg",
                "image_large_url": picture + "AAAA1280/16x9-1280.jpg",
            },
        )

    def test_every_item_says_when_its_own_source_delivered_it(self) -> None:
        # The display drops an item by this time while the data part cannot run (no network).
        data = support.aged(self.data(), 500)
        data = support.aged(data, 640, "bbc-arabic")
        again = self.data(data)
        self.assertEqual(self.net.source_requests(), [BBC])
        times = {item["source"]: item["fetched"] for item in again["categories"]["headlines"]}
        self.assertEqual(times["BBC Arabic"], support.now())
        self.assertEqual(times["France 24"], data["fetched"]["france24-arabic"])

    def test_sources_of_a_category_take_turns_in_the_order_of_the_catalog(self) -> None:
        sources = [item["source"] for item in self.data()["categories"]["headlines"]]
        self.assertEqual(sources[:3], ["tagesschau", "BBC Arabic", "France 24"])
        languages = [item["language"] for item in self.data()["categories"]["headlines"]][:3]
        self.assertEqual(languages, ["de", "ar", "ar"])

    def test_limits_of_the_lists(self) -> None:
        entries = [support.tagesschau_entry(number) for number in range(15)]
        self.net.answers[HOME] = self.net.answers[SECTIONS] = support.tagesschau_answer(entries)
        for address in (HEISE, BBC, FRANCE24):
            self.net.answers[address] = support.rss(12)
        data = self.data(sources=(*support.TAGESSCHAU, "tagesschau-regional-hh", "heise-tech"))
        lengths = {category: len(items) for category, items in data["categories"].items()}
        self.assertEqual(lengths, {**dict.fromkeys(source.CATEGORIES, 10), "headlines": 8})
        both = self.data(sources=("tagesschau-headlines", "bbc-arabic"))
        self.assertEqual(len(both["categories"]["headlines"]), 13, "8 and 5")

    def test_a_regional_source_asks_for_its_state(self) -> None:
        self.fetch(sources=("tagesschau-regional-be",))
        self.assertEqual(self.net.source_requests(), [SECTIONS + "regions=3"])
        self.fetch(sources=("tagesschau-regional-th",))
        self.assertEqual(self.net.source_requests(), [SECTIONS + "regions=16"])

    def test_addresses_of_the_sources(self) -> None:
        result = self.fetch()
        self.assertEqual(self.net.source_requests(), IN_CATALOG_ORDER)
        self.assertNotIn("incomplete", result)

    def test_addresses_can_be_redirected(self) -> None:
        local = "http://127.0.0.1:1/"
        self.net.answers[local + "ts"] = self.net.answers[HOME]
        self.net.answers[local + "rss"] = self.net.answers[FRANCE24]
        names = ("ALUDRA_TAGESSCHAU", "ALUDRA_TAGESSCHAU_W", "ALUDRA_TAGESSCHAU_N")
        redirected = dict.fromkeys(names, local + "ts?")
        feeds = ("ALUDRA_RSS_TECH", "ALUDRA_RSS_BBC", "ALUDRA_RSS_F24")
        redirected.update(dict.fromkeys(feeds, local + "rss"))
        with mock.patch.dict(os.environ, redirected):
            self.fetch(sources=(*support.ALL_SOURCES, "tagesschau-regional-by"))
        self.assertTrue(all(url.startswith(local) for url in self.net.source_requests()))
        self.assertIn(local + "ts?regions=2", self.net.requests)

    def test_ids_nobody_knows_are_left_out(self) -> None:
        request = self.request()
        request["settings"]["sources"] += [{"value": "gone", "label": "x"}, "odd", None]
        self.assertEqual(tuple(source.fetch(request)["data"]["fetched"]), support.ALL_SOURCES)


class DueTest(support.NewsCase):
    """Only sources that are due are asked. `next_s` names the next one."""

    def test_fresh_sources_are_not_asked_again(self) -> None:
        first = self.fetch()
        self.assertEqual(first["next_s"], 1200)
        second = self.fetch(first["data"])
        self.assertEqual(self.net.requests, [])
        self.assertEqual(second["data"], first["data"])
        self.assertNotIn("incomplete", second)

    def test_a_source_is_due_one_minute_before_its_interval(self) -> None:
        data = self.data()
        result = self.fetch(support.aged(data, 1139))
        self.assertEqual(self.net.requests, [])
        self.assertEqual(result["next_s"], 61)
        result = self.fetch(support.aged(data, 1140, "heise-tech", "france24-arabic"))
        self.assertEqual(self.net.source_requests(), [HEISE, FRANCE24])
        fetched = result["data"]["fetched"]
        self.assertEqual(fetched["tagesschau-headlines"], data["fetched"]["tagesschau-headlines"])
        self.assertGreaterEqual(fetched["heise-tech"], data["fetched"]["heise-tech"])

    def test_next_s_counts_from_the_oldest_source(self) -> None:
        data = self.data()
        result = self.fetch(support.aged(data, 500, "tagesschau-sports"))
        self.assertEqual(result["next_s"], 700)
        result = self.fetch(support.aged(data, 1139, "tagesschau-sports"))
        self.assertEqual(result["next_s"], 61)

    def test_time_from_the_future_counts_as_due(self) -> None:
        self.fetch(support.aged(self.data(), -5000, "tagesschau-world"))
        self.assertEqual(self.net.source_requests(), [SECTIONS + "ressort=ausland"])

    def test_a_source_chosen_later_is_fetched_alone(self) -> None:
        data = support.aged(self.data(), 300)
        result = self.fetch(data, sources=(*support.ALL_SOURCES, "tagesschau-regional-hh"))
        self.assertEqual(self.net.source_requests(), [SECTIONS + "regions=6"])
        self.assertTrue(result["data"]["categories"]["regional"])
        self.assertEqual(result["next_s"], 900)

    def test_a_source_no_longer_chosen_keeps_nothing(self) -> None:
        data = self.data(sources=(*support.ALL_SOURCES, "tagesschau-regional-be"))
        result = self.fetch(data)
        self.assertEqual(self.net.requests, [])
        self.assertEqual(result["data"]["categories"]["regional"], [])
        self.assertNotIn("tagesschau-regional-be", result["data"]["fetched"])
        self.assertNotIn("regional", result["data"]["offered"])

    def test_sources_not_asked_in_time_wait_for_the_next_run(self) -> None:
        clock = self.clock

        def slow_section(
            url: str, limit_bytes: int, timeout_s: float = 15, redirect_hosts: Collection[str] = ()
        ) -> bytes:
            if url == ECONOMY:
                clock.now += 13
            return support.FakeNet.download(self.net, url, limit_bytes, timeout_s, redirect_hosts)

        with (
            mock.patch.object(time, "monotonic", clock.monotonic),
            plugin_testing.network_replaced(slow_section),
        ):
            result = self.fetch()
        self.assertEqual(self.net.source_requests(), [HOME, ECONOMY])
        fetched = result["data"]["fetched"]
        asked = [key for key, value in fetched.items() if value]
        self.assertEqual(asked, ["tagesschau-headlines", "tagesschau-business"])
        self.assertTrue(result["incomplete"])
        result = self.fetch(result["data"])
        self.assertEqual(len(self.net.source_requests()), ALL_SOURCES - 2)
        self.assertNotIn("incomplete", result)

    def test_items_older_than_the_limit_are_dropped(self) -> None:
        data = support.aged(self.data(), state.MAX_AGE_S - 1)
        data = support.aged(data, 1, "heise-tech")
        self.net.fail_all_sources()
        result = self.fetch(data)
        self.assertEqual(result["data"]["categories"]["tech"], [])
        self.assertIsNone(result["data"]["fetched"]["heise-tech"])
        headlines = data["categories"]["headlines"]
        self.assertEqual(result["data"]["categories"]["headlines"], headlines)
