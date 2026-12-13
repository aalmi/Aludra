"""The sources the user chooses: none until then, only the chosen ones asked and offered.

No news source is preset. Whoever switches the plugin on chooses the sources from the catalog,
each with a word on its terms (suggestions.py).
"""

from __future__ import annotations

import json

from plugins.news import catalog, source
from plugins.news.tests import support
from plugins.news.tests.support import BBC, HEISE, HOME, SECTIONS

DESCRIPTION = json.loads(catalog.FILE.with_name("plugin.json").read_text(encoding="utf-8"))
SETTINGS = {entry["key"]: entry for entry in DESCRIPTION["settings"]}


class NothingPresetTest(support.NewsCase):
    """Out of the box no source is chosen and nothing is asked."""

    def test_sources_are_a_search_with_suggestions_and_nothing_preset(self) -> None:
        sources = SETTINGS["sources"]
        self.assertEqual((sources["type"], sources.get("default")), ("search", None))
        self.assertTrue(sources["browse"])
        self.assertEqual(
            set(SETTINGS), {"sources", "own_sources", "category"}, "no switch per source"
        )

    def test_without_a_chosen_source_the_plugin_asks_for_one_and_asks_nobody(self) -> None:
        for chosen in ([], None, "tagesschau", [{"value": "gone"}]):
            with self.subTest(chosen=chosen):
                request = self.request()
                request["settings"]["sources"] = chosen
                self.assertEqual(source.fetch(request), {"setup": source.SETUP_SOURCES})
                self.assertEqual(self.net.requests, [])

    def test_the_categories_of_the_setting_are_those_of_the_catalog(self) -> None:
        values = [option["value"] for option in SETTINGS["category"]["options"]]
        self.assertEqual(tuple(values), catalog.CATEGORIES)


class ChosenSourcesTest(support.NewsCase):
    """Only what the user chose is asked, kept and offered."""

    def test_only_the_chosen_sources_are_asked(self) -> None:
        data = self.data(sources=("heise-tech", "bbc-arabic"))
        self.assertEqual(self.net.source_requests(), [HEISE, BBC])
        self.assertEqual(data["offered"], ["headlines", "tech"])
        headlines = data["categories"]["headlines"]
        self.assertEqual({item["source"] for item in headlines}, {"BBC Arabic"})
        self.assertEqual(data["categories"]["world"], [])

    def test_tagesschau_serves_six_categories(self) -> None:
        data = self.data(sources=(*support.TAGESSCHAU, "tagesschau-regional-be"))
        self.assertEqual(data["offered"], [key for key in catalog.CATEGORIES if key != "tech"])
        self.assertTrue(all(url.startswith((HOME, SECTIONS)) for url in self.net.source_requests()))

    def test_a_source_that_is_gone_is_left_out(self) -> None:
        # DER SPIEGEL was removed on 13.12.2026. A setting that still names it must not disturb.
        old = [{"value": "spiegel-headlines", "label": "DER SPIEGEL, Schlagzeilen"}]
        request = self.request(sources=("bbc-arabic",))
        request["settings"]["sources"] = old + request["settings"]["sources"]
        result = source.fetch(request)
        self.assertEqual(self.net.source_requests(), [BBC])
        self.assertEqual(result["data"]["offered"], ["headlines"])
        self.assertNotIn("spiegel-headlines", result["data"]["fetched"])
        alone = self.request()
        alone["settings"]["sources"] = old
        self.assertEqual(source.fetch(alone), {"setup": "sources"})

    def test_a_category_that_is_not_offered_shows_the_first_one(self) -> None:
        self.assertEqual(self.data(sources=("heise-tech",))["offered"], ["tech"])
        result = self.fetch(sources=("heise-tech",), category="sports")
        self.assertNotIn("incomplete", result, "nothing to load for a list that is not shown")

    def test_a_source_given_up_keeps_none_of_its_items(self) -> None:
        data = self.data()
        self.assertTrue(data["categories"]["tech"])
        without = [key for key in support.ALL_SOURCES if key != "heise-tech"]
        later = self.data(support.aged(data, 2000), sources=without)
        self.assertEqual(later["categories"]["tech"], [])
        self.assertNotIn("tech", later["offered"])
        self.assertNotIn("heise-tech", later["fetched"])
        self.assertNotIn(HEISE, self.net.requests)


class BbcTest(support.NewsCase):
    """BBC Arabic serves the headlines, in turn with tagesschau when both are chosen."""

    def test_headlines_of_tagesschau_and_bbc_alternate(self) -> None:
        data = self.data(sources=("tagesschau-headlines", "bbc-arabic"))
        sources = [item["source"] for item in data["categories"]["headlines"]]
        self.assertEqual(sources, ["tagesschau", "BBC Arabic"] * 3)
        bbc = data["categories"]["headlines"][1]
        self.assertEqual((bbc["site"], bbc["language"]), ("bbc.com/arabic", "ar"))

    def test_bbc_fails_the_headlines_keep_its_previous_items(self) -> None:
        chosen = ("tagesschau-headlines", "bbc-arabic")
        data = support.aged(self.data(sources=chosen), 1500)
        self.net.fail(BBC)
        result = self.fetch(data, sources=chosen)
        self.assertTrue(result["incomplete"])
        self.assertEqual(self.net.source_requests(), [HOME, BBC])
        headlines = result["data"]["categories"]["headlines"]
        before = data["categories"]["headlines"]
        self.assertEqual(headlines[1::2], before[1::2], "the items of the BBC stay")
        self.assertEqual({item["fetched"] for item in headlines[::2]}, {support.now()})
        fetched = result["data"]["fetched"]
        self.assertEqual(fetched["bbc-arabic"], data["fetched"]["bbc-arabic"])
