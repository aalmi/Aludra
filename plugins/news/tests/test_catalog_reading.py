"""Sources of an invented catalog: text without pictures, cut items, filtered links, limits."""

from __future__ import annotations

import copy
import json
from collections.abc import Collection
from typing import Any
from unittest import mock

from plugins.news import catalog, feeds, items, source
from plugins.news.tests import support
from tests.lib import plugin_testing

FEED = "https://feed.example/rss"
# Arabic letters take two bytes each: the heaviest items a feed can give.
LETTER = "ب"


def entry(number: int, link: str = "https://nachrichten.example/a", **sizes: int) -> str:
    """Return an RSS item with a picture in each way a feed can attach one."""
    title = (LETTER * sizes.get("title", 0) or f"Meldung {number}").replace(LETTER, str(number), 1)
    text = LETTER * sizes.get("text", 0) or f"Text der Meldung {number}, lang genug zum Lesen."
    return (
        f"<item><title>{title}</title><description>{text}</description><link>{link}</link>"
        f'<enclosure url="https://feed.example/{number}.jpg" type="image/jpeg"/>'
        f'<media:content url="https://feed.example/{number}-gross.jpg" medium="image"/></item>'
    )


def feed(*entries: str) -> bytes:
    """Return an RSS feed with these items."""
    media = 'xmlns:media="http://search.yahoo.com/mrss/"'
    return f'<?xml version="1.0"?><rss {media}><channel>{"".join(entries)}</channel></rss>'.encode()


def sources(count: int = 1, **changes: Any) -> tuple[catalog.Source, ...]:
    """Return an invented catalog of `count` sources of one operator, each with `changes`."""
    document = support.invented()
    first = document["sources"][0]
    document["sources"] = [
        {**copy.deepcopy(first), **changes, "id": f"beispiel-{n}", "address": f"{FEED}/{n}"}
        for n in range(count)
    ]
    return catalog.check(document)


class CatalogReadingCase(support.NewsCase):
    """Runs the plugin on an invented catalog and notes the limit of every request."""

    def setUp(self) -> None:
        """Note the limits the plugin gives the network as well."""
        super().setUp()
        self.limits: dict[str, int] = {}
        answer = self.net.download

        def download(
            url: str, limit_bytes: int, timeout_s: float = 0, redirect_hosts: Collection[str] = ()
        ) -> bytes:
            del timeout_s, redirect_hosts  # no test waits, no stand-in redirects
            self.limits[url] = limit_bytes
            return answer(url, limit_bytes)

        plugin_testing.replace_network(self, download)

    def use(self, chosen: tuple[catalog.Source, ...], answer: bytes) -> list[str]:
        """Let the invented catalog stand in for the shipped one and every feed give `answer`."""
        patch = mock.patch.object(catalog, "sources", lambda: chosen)
        patch.start()
        self.addCleanup(patch.stop)
        self.net.answers[FEED] = answer
        return [chosen_source.id for chosen_source in chosen]

    def run_on(self, ids: Collection[str]) -> dict[str, Any]:
        """Return `data` with these sources chosen."""
        return self.data(sources=ids)


class TextOnlyTest(CatalogReadingCase):
    """A source without pictures asks for none and still shows its items."""

    def test_no_picture_is_asked_for_and_the_items_say_so(self) -> None:
        ids = self.use(sources(), feed(entry(1), entry(2)))
        data = self.run_on(ids)
        self.assertEqual(self.net.picture_requests(), [])
        found = data["categories"]["headlines"]
        self.assertEqual(len(found), 2)
        for item in found:
            self.assertTrue(item["text_only"])
            self.assertIsNone(item["image_url"])
            self.assertIsNone(item["image"])
            self.assertEqual(item["url"], "https://nachrichten.example/a")
        self.assertEqual(support.stored_pictures(self.files_dir), set())

    def test_a_link_that_is_not_https_is_left_out(self) -> None:
        ids = self.use(sources(), feed(entry(1, "http://nachrichten.example/a")))
        (item,) = self.run_on(ids)["categories"]["headlines"]
        self.assertIsNone(item["url"])

    def test_the_limit_of_each_source_goes_to_the_network(self) -> None:
        ids = self.use(sources(limit_bytes=20_000), feed(entry(1)))
        self.run_on(ids)
        self.assertEqual(self.limits, {f"{FEED}/0": 20_000})

    def test_a_feed_beyond_its_limit_is_refused(self) -> None:
        ids = self.use(sources(limit_bytes=10_000), feed(*(entry(n) for n in range(60))))
        with self.assertRaises(source.NewsError):
            self.run_on(ids)


class FilterTest(CatalogReadingCase):
    """A link filter keeps one language of a site, a headline is shown once."""

    def test_only_items_whose_link_holds_the_filter_are_kept(self) -> None:
        answer = feed(
            entry(1, "https://nachrichten.example/it/eins"),
            entry(2, "https://nachrichten.example/en/zwei"),
            entry(3, "https://nachrichten.example/it/drei"),
        )
        ids = self.use(sources(link_filter="/it/"), answer)
        titles = [item["title"] for item in self.run_on(ids)["categories"]["headlines"]]
        self.assertEqual(titles, ["Meldung 1", "Meldung 3"])

    def test_a_repeated_headline_is_shown_once_and_max_items_holds(self) -> None:
        repeated = [entry(1), entry(1), *(entry(n) for n in range(2, 9))]
        ids = self.use(sources(max_items=3), feed(*repeated))
        titles = [item["title"] for item in self.run_on(ids)["categories"]["headlines"]]
        self.assertEqual(titles, ["Meldung 1", "Meldung 2", "Meldung 3"])


class LengthTest(CatalogReadingCase):
    """A condition like "at most 250 characters per entry" holds for headline and text together."""

    def length_of(self, max_chars: int, title: int, text: int) -> dict[str, Any]:
        ids = self.use(sources(max_chars=max_chars), feed(entry(1, title=title, text=text)))
        (item,) = self.run_on(ids)["categories"]["headlines"]
        shortened: dict[str, Any] = item
        return shortened

    def test_an_item_of_exactly_the_length_stays_whole(self) -> None:
        item = self.length_of(250, 100, 150)
        self.assertEqual((len(item["title"]), len(item["text"])), (100, 150))
        self.assertFalse(item["text"].endswith(items.ELLIPSIS))

    def test_one_character_more_cuts_the_text(self) -> None:
        item = self.length_of(250, 100, 151)
        self.assertEqual(len(item["title"]) + len(item["text"]), 250)
        self.assertTrue(item["text"].endswith(items.ELLIPSIS))

    def test_a_long_headline_takes_all_the_room(self) -> None:
        item = self.length_of(60, 100, 150)
        self.assertEqual(len(item["title"]), 60)
        self.assertTrue(item["title"].endswith(items.ELLIPSIS))
        self.assertIsNone(item["text"])

    def test_too_little_room_for_text_leaves_it_out(self) -> None:
        item = self.length_of(100, 100 - items.TEXT_MIN + 1, 150)
        self.assertIsNone(item["text"])


class SizeTest(CatalogReadingCase):
    """The most a user can choose stays below the limit of the service for `data`."""

    def test_eight_sources_of_the_heaviest_items_fit(self) -> None:
        description = json.loads((support.DATA.parents[1] / "plugin.json").read_text())
        most: dict[str, Any] = description["settings"][0]
        link = "https://nachrichten.example/" + "a" * (items.LINK_LENGTH_MAX - 27)
        heaviest = [
            entry(n, link, title=feeds.TITLE_LENGTH, text=feeds.TEXT_LENGTH)
            for n in range(catalog.ITEMS_MAX)
        ]
        ids = self.use(sources(most["max"], language="ar"), feed(*heaviest))
        data = self.run_on(ids)
        size = len(json.dumps(data, ensure_ascii=False).encode())
        self.assertLess(size, 256_000)
        kept = len(data["categories"]["headlines"])
        self.assertGreater(kept, most["max"] * catalog.ITEMS_MAX * 0.8, "most items are kept")
