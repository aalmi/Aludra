"""The catalog of news sources: its rules and its agreement with plugin.json."""

from __future__ import annotations

import copy
import datetime
import json
import unittest
from pathlib import Path
from typing import Any

from frame_kit import net

from plugins.news import catalog, reading
from plugins.news.tests import support
from plugins.news.tests.support import invented

PLUGIN = catalog.FILE.parent
DESCRIPTION = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
DATA_SOURCES = (PLUGIN.parents[1] / "docs" / "data-sources.md").read_text(encoding="utf-8")
LEGACY = {"tagesschau", "heise", "bbc", "france24"}
# The old operators that keep their pictures (decision of the owner, 08.12.2026). heise and
# France 24 show text only since.
WITH_PICTURES = {"tagesschau", "bbc"}
# The terms are read again once a year (plan of the sources, 5.4).
READ_AGAIN_DAYS = 366


class RulesTest(unittest.TestCase):
    """What `catalog.check` refuses."""

    def assert_refused(self, document: dict[str, Any], why: str) -> None:
        with self.assertRaises(catalog.CatalogError, msg=why):
            catalog.check(document)

    def test_the_invented_catalog_passes(self) -> None:
        (only,) = catalog.check(invented())
        self.assertEqual((only.id, only.operator.name), ("beispiel-headlines", "Beispiel"))
        self.assertIsNone(only.max_chars)

    def test_a_new_source_needs_terms_that_allow_its_text(self) -> None:
        for verdict in ("unclear", "not_allowed", "maybe"):
            document = invented()
            document["operators"]["beispiel"]["terms"]["verdict"] = verdict
            self.assert_refused(document, verdict)

    def test_only_an_old_source_may_stand_on_unclear_terms_never_on_forbidden(self) -> None:
        document = invented()
        document["operators"]["beispiel"]["legacy"] = True
        document["operators"]["beispiel"]["terms"]["verdict"] = "unclear"
        catalog.check(document)
        document["operators"]["beispiel"]["terms"]["verdict"] = "not_allowed"
        self.assert_refused(document, "text not allowed")

    def test_pictures_need_terms_that_allow_them(self) -> None:
        document = invented()
        document["operators"]["beispiel"]["pictures"] = True
        self.assert_refused(document, "pictures unclear")
        document["operators"]["beispiel"]["terms"]["pictures"] = "allowed"
        catalog.check(document)

    def test_broken_entries_are_refused(self) -> None:
        breaks = {
            "category": "arabic",
            "reader": "scraper",
            "language": "nl",
            "address": "http://feed.example/rss",
            "max_items": 0,
            "limit_bytes": catalog.LIMIT_BYTES_MAX + 1,
            "max_chars": catalog.CHARS_MIN - 1,
            "countries": ["de"],
            "order": "random",
            "id": "Beispiel Nachrichten",
            "operator": "unknown",
        }
        for key, value in breaks.items():
            document = invented()
            document["sources"][0][key] = value
            self.assert_refused(document, key)
        document = invented()
        document["sources"][0]["address"] = "https://other.example/rss"
        self.assert_refused(document, "host not named by the operator")

    def test_of_the_old_operators_only_three_may_show_pictures_on_unclear_terms(self) -> None:
        self.assertEqual(set(catalog.LEGACY_PICTURES), WITH_PICTURES)
        for key, allowed in (("tagesschau", True), ("heise", False), ("beispiel", False)):
            document = invented()
            operator = document["operators"].pop("beispiel")
            document["operators"][key] = {**operator, "legacy": True, "pictures": True}
            document["sources"][0]["operator"] = key
            if allowed:
                catalog.check(document)
            else:
                self.assert_refused(document, f"{key} with pictures")

    def test_name_site_hosts_and_day_must_be_proper(self) -> None:
        operator_breaks: dict[str, list[Any]] = {
            "name": [None, "", "   "],
            "hosts": [["Feed.example"], ["feed"], ["feed.example/rss"], []],
        }
        for key, values in operator_breaks.items():
            for value in values:
                document = invented()
                document["operators"]["beispiel"][key] = value
                self.assert_refused(document, f"{key} {value!r}")
        for value in (None, ""):
            document = invented()
            document["sources"][0]["site"] = value
            self.assert_refused(document, f"site {value!r}")
        for day in ("2026-02-30", "2026-13-01", "7.12.2026", 20261207):
            document = invented()
            document["operators"]["beispiel"]["terms"]["read"] = day
            self.assert_refused(document, f"day {day!r}")

    def test_broken_operators_and_lists_are_refused(self) -> None:
        document = invented()
        del document["operators"]["beispiel"]["note"]["ar"]
        self.assert_refused(document, "a language without its note")
        document = invented()
        document["operators"]["beispiel"]["terms"]["read"] = None
        self.assert_refused(document, "new source without a day of reading")
        document = invented()
        document["sources"].append(copy.deepcopy(document["sources"][0]))
        self.assert_refused(document, "id twice")
        document = invented()
        document["operators"]["unused"] = copy.deepcopy(document["operators"]["beispiel"])
        self.assert_refused(document, "operator without a source")


class ShippedCatalogTest(unittest.TestCase):
    """`sources.json` as it is shipped, against plugin.json and the documents."""

    def test_only_the_old_sources_are_legacy_and_two_of_them_keep_their_pictures(self) -> None:
        operators = {source.operator.id: source.operator for source in catalog.sources()}
        self.assertEqual({key for key, operator in operators.items() if operator.legacy}, LEGACY)
        pictured = {key for key, operator in operators.items() if operator.pictures}
        self.assertEqual(pictured, WITH_PICTURES, "tagesschau and BBC Arabic only")

    def test_every_host_is_in_network_and_network_holds_nothing_else(self) -> None:
        hosts = {host for source in catalog.sources() for host in source.operator.hosts}
        self.assertEqual(hosts, set(DESCRIPTION["network"]))

    def test_languages_and_countries_of_the_listing_are_those_of_the_sources(self) -> None:
        languages = {source.language for source in catalog.sources()}
        countries = {country for source in catalog.sources() for country in source.countries}
        self.assertEqual(set(DESCRIPTION["content_languages"]), languages)
        self.assertEqual(set(DESCRIPTION["source_countries"]), countries)

    def test_terms_were_read_within_the_year(self) -> None:
        today = datetime.date.today()
        for source in catalog.sources():
            read = source.operator.terms["read"]
            if read is not None:
                age = today - datetime.date.fromisoformat(read)
                self.assertLess(age.days, READ_AGAIN_DAYS, f"read the terms of {source.id} again")
                self.assertGreaterEqual(age.days, 0, f"{source.id}: read on a day to come")

    def test_every_operator_has_its_row_in_the_data_sources_and_its_credit(self) -> None:
        named_in = DESCRIPTION["credits"]
        for source in catalog.sources():
            operator = source.operator
            self.assertIn(f"\n| {operator.terms['section']} |", DATA_SOURCES, operator.id)
            named = [c for c in named_in if operator.name in c["source"] or source.site in c["url"]]
            self.assertTrue(named, f"credits name {operator.name}")

    def test_every_id_may_be_stored_in_the_setting(self) -> None:
        (setting,) = [spec for spec in DESCRIPTION["settings"] if spec["key"] == "sources"]
        for source in catalog.sources():
            self.assertRegex(source.id, f"^(?:{setting['pattern']})$")

    def test_addresses_are_unique(self) -> None:
        addresses = [source.address for source in catalog.sources()]
        self.assertEqual(len(addresses), len(set(addresses)))

    def test_ordered_puts_the_country_first_then_the_language(self) -> None:
        ranked = catalog.ordered("XX", "ar")
        languages = [source.language for source in ranked]
        self.assertEqual(languages[: languages.count("ar")], ["ar"] * languages.count("ar"))
        self.assertEqual(catalog.ordered(None, None), list(catalog.sources()))
        self.assertTrue(set(catalog.ordered("DE", "ar")[0].countries) == {"DE"})

    def test_the_catalog_file_is_read_with_the_plugin(self) -> None:
        self.assertEqual(catalog.FILE, Path(catalog.__file__).with_name("sources.json"))


class LargeFeedTest(support.NewsCase):
    """The feed of The White House carries whole articles: about 570 000 characters."""

    def test_the_shipped_limit_lets_such_a_feed_through_and_the_items_stay_short(self) -> None:
        (white_house,) = [s for s in catalog.sources() if s.id == "white-house"]
        article = "<p>" + "Ein langer Satz der erfundenen Mitteilung. " * 2000 + "</p>"
        items = "".join(
            f"<item><title>Mitteilung {n}</title><link>https://www.whitehouse.gov/news/{n}/</link>"
            f"<description>Kurz {n}. {'Wort ' * 200}</description>"
            f"<content:encoded><![CDATA[{article}]]></content:encoded></item>"
            for n in range(7)
        )
        feed = (
            '<?xml version="1.0"?><rss xmlns:content="http://purl.org/rss/1.0/modules/content/">'
            f"<channel>{items}</channel></rss>"
        ).encode()
        self.assertGreater(len(feed), 570_000)
        self.assertGreater(white_house.limit_bytes, len(feed) * 2, "room for the feed to grow")
        self.net.answers[white_house.address] = feed
        found = reading.read(white_house)
        self.assertEqual(len(found), 7)
        for item in found:
            self.assertLessEqual(len(item["text"]), 400)
            self.assertTrue(item["text"].endswith("…"))
            self.assertEqual(item["source"], "The White House")
            self.assertIsNone(item["image_url"])
        self.net.answers[white_house.address] = feed + b" " * white_house.limit_bytes
        with self.assertRaises(net.FetchError):
            reading.read(white_house)
