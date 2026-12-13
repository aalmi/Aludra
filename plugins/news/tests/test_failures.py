"""A failing source of the news keeps its last items and is repeated alone."""

from __future__ import annotations

from typing import Any

from frame_kit import net

from plugins.news import source, state
from plugins.news.tests import support
from plugins.news.tests.support import BBC, FRANCE24, HEISE, HOME

ALL_SOURCES = len(support.ALL_SOURCES)


class FailureTest(support.NewsCase):
    """What stays when sources do not answer, or answer something else than news."""

    def test_one_source_fails_without_previous(self) -> None:
        self.net.fail(HEISE)
        result = self.fetch()
        self.assertTrue(result["incomplete"])
        self.assertEqual(result["data"]["categories"]["tech"], [])
        self.assertIsNone(result["data"]["fetched"]["heise-tech"])
        self.assertTrue(result["data"]["categories"]["headlines"])
        self.assertEqual(result["next_s"], 1200)

    def test_one_source_fails_with_previous(self) -> None:
        data = support.aged(self.data(), 1500)
        self.net.fail(HEISE)
        result = self.fetch(data)
        self.assertTrue(result["incomplete"])
        self.assertEqual(result["data"]["categories"]["tech"], data["categories"]["tech"])
        fetched, before = result["data"]["fetched"], data["fetched"]
        self.assertEqual(fetched["heise-tech"], before["heise-tech"])
        self.assertGreater(fetched["tagesschau-headlines"], before["tagesschau-headlines"])
        self.assertEqual(result["next_s"], 1200)
        self.net.answers[HEISE] = support.recorded("heise-top-atom.xml")
        result = self.fetch(result["data"])
        self.assertEqual(self.net.source_requests(), [HEISE])
        self.assertNotIn("incomplete", result)

    def test_every_source_fails_without_previous(self) -> None:
        self.net.fail_all_sources()
        with self.assertRaises(source.NewsError) as raised:
            self.fetch()
        cause = raised.exception.__cause__
        self.assertTrue(isinstance(cause, net.FetchError) and cause.offline)

    def test_every_source_fails_with_previous(self) -> None:
        data = support.aged(self.data(), 3000)
        self.net.fail_all_sources()
        result = self.fetch(data)
        self.assertEqual(result["data"], data)
        self.assertTrue(result["incomplete"])

    def test_every_source_failing_for_two_hours_leaves_no_news(self) -> None:
        # The service would keep showing the last data after an error, as if it were current.
        data = support.aged(self.data(), state.MAX_AGE_S)
        self.net.fail_all_sources()
        result = self.fetch(data)
        self.assertTrue(result["incomplete"])
        for category, items in result["data"]["categories"].items():
            self.assertEqual(items, [], category)
        self.assertEqual(set(result["data"]["fetched"].values()), {None})
        self.assertEqual(support.stored_pictures(self.files_dir), set())

    def test_items_from_the_future_count_as_old(self) -> None:
        data = support.aged(self.data(), -state.MAX_AGE_S, "heise-tech")
        self.net.fail(support.HEISE)
        self.assertEqual(self.data(data)["categories"]["tech"], [])

    def test_one_feed_fails_its_category_keeps_its_previous_items(self) -> None:
        arabic = ("bbc-arabic", "france24-arabic")
        data = support.aged(self.data(sources=arabic), 1500)
        self.net.fail(FRANCE24)
        self.net.answers[BBC] = support.rss(2, "Neu", "ichef.bbci.co.uk")
        headlines = self.data(data, sources=arabic)["categories"]["headlines"]
        self.assertEqual(
            [item["source"] for item in headlines],
            ["BBC Arabic", "France 24", "BBC Arabic", "France 24", "France 24"],
        )
        self.assertEqual([item["title"] for item in headlines[::2]][:2], ["Neu 0", "Neu 1"])
        previous = [item["title"] for item in support.items_of(data, "france24-arabic")]
        kept = [headlines[1]["title"], headlines[3]["title"], headlines[4]["title"]]
        self.assertEqual(kept, previous)

    def test_only_one_feed_of_a_category_ever_answered(self) -> None:
        self.net.fail(BBC)
        result = self.fetch(sources=("bbc-arabic", "france24-arabic"))
        sources = [item["source"] for item in result["data"]["categories"]["headlines"]]
        self.assertEqual(sources, ["France 24"] * 3)
        self.assertTrue(result["incomplete"])

    def test_answers_that_are_not_news_count_as_failed(self) -> None:
        odd_answers = (
            b"<!doctype html><html><body>Wartung</body></html>",
            b"[1, 2, 3]",
            b'{"news": "keine"}',
            b'{"news": []}',
            b'{"news": [1, null, "x", {"title": 7}, {"title": "Ohne Bild"}]}',
            b"\xff\xfe\x00",
        )
        chosen = (*support.TAGESSCHAU, "heise-tech")
        for answer in odd_answers:
            with self.subTest(answer=answer):
                self.net.answers[HOME] = self.net.answers[HEISE] = answer
                result = self.fetch(sources=chosen)
                self.assertTrue(result["incomplete"])
                self.assertEqual(result["data"]["categories"]["headlines"], [])
                self.assertEqual(result["data"]["categories"]["tech"], [])
                self.assertTrue(result["data"]["categories"]["sports"])

    def test_previous_data_of_an_unknown_shape_is_ignored(self) -> None:
        odd: tuple[Any, ...] = (
            "x",
            [],
            {"categories": []},
            {"categories": {"tech": [1, {}]}, "fetched": 3},
            {"categories": {"tech": [{"feed": 3}]}, "fetched": {"heise-tech": "x"}},
        )
        for previous in odd:
            with self.subTest(previous=previous):
                result = self.fetch(previous)
                self.assertEqual(len(self.net.source_requests()), ALL_SOURCES)
                self.assertNotIn("incomplete", result)
