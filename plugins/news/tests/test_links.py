"""Links to the shown news for the phone page, and when an item was published."""

from __future__ import annotations

import unittest

from plugins.news import feeds, items, source, state
from plugins.news.tests import support
from plugins.news.tests.support import BBC
from service.frame_service.plugins.results import check_fetch

# 29.11.2026, 21:41 in Berlin.
EXPECTED = 1795984860
PICTURE = '<enclosure url="https://ichef.bbci.co.uk/a.jpg"/>'


def rss_with_links(*links: str) -> bytes:
    """Return an RSS feed of the BBC with one item per link, each with a picture."""
    entries = "".join(
        f"<item><title>Meldung {n}</title><link>{link}</link>{PICTURE}</item>"
        for n, link in enumerate(links)
    )
    return f"<rss><channel>{entries}</channel></rss>".encode()


def published(body: str) -> int | None:
    """Return when the one entry of a feed with this content was published."""
    root = feeds.parse(f"<feed>{body}</feed>".encode())
    moment: int | None = feeds.items_of(root, pictures=False)[0]["published"]
    return moment


class LinksTest(support.NewsCase):
    """`links` of the result: the items of the shown category that have an https address."""

    def test_the_shown_category_in_its_order(self) -> None:
        result = self.fetch()
        shown = result["data"]["categories"]["headlines"]
        with_address = [item for item in shown if item["url"]]
        self.assertEqual(
            [link["url"] for link in result["links"]], [i["url"] for i in with_address]
        )
        first, link = with_address[0], result["links"][0]
        self.assertEqual(
            link,
            {
                "title": first["title"],
                "source": first["source"],
                "url": first["url"],
                "language": first["language"],
                "time": first["published"],
                "until": first["fetched"] + state.MAX_AGE_S,
            },
        )

    def test_another_category_brings_its_own_links(self) -> None:
        result = self.fetch(category="tech")
        self.assertEqual({link["source"] for link in result["links"]}, {"heise online"})

    def test_the_service_takes_them(self) -> None:
        result = self.fetch()
        self.assertEqual(len(check_fetch(result).links or ()), len(result["links"]))

    def test_only_https_and_at_most_50(self) -> None:
        good, plain = "https://www.bbc.com/arabic/a", "http://127.0.0.1:8080/b"
        self.net.answers[BBC] = rss_with_links(plain, good)
        result = self.fetch(sources=("bbc-arabic",))
        self.assertEqual(len(result["data"]["categories"]["headlines"]), 2)
        self.assertEqual([link["url"] for link in result["links"]], [good])
        many = [
            {"title": "T", "source": "S", "url": f"https://n.example/{n}", "fetched": 1}
            for n in range(60)
        ]
        self.assertEqual(len(items.links(many, 10)), 50)

    def test_a_bad_entry_is_no_link_and_fails_nothing(self) -> None:
        good = "https://www.bbc.com/arabic/gut"
        # Blank, tab and DEL inside an address: what XML lets through and the service refuses.
        bad = [
            "https://www.bbc.com/arabic/a b",
            "https://www.bbc.com/arabic/a\tb",
            "https://x.de/a\x7fb",
        ]
        self.net.answers[BBC] = rss_with_links(good, *bad).replace(
            b"</title>", b"</title><pubDate>Mon, 01 Jan 1900 00:00:00 GMT</pubDate>", 1
        )
        result = self.fetch(sources=("bbc-arabic",))
        shown = result["data"]["categories"]["headlines"]
        self.assertEqual(len(shown), 4, "data keeps every item")
        self.assertEqual([link["url"] for link in result["links"]], [good])
        self.assertIsNone(result["links"][0]["time"], "a date before 1970 is no time")
        self.assertEqual(len(check_fetch(result).links or ()), 1, "the service takes the rest")

    def test_a_control_character_in_an_address_is_no_link(self) -> None:
        # JSON (tagesschau.de) can spell what XML cannot.
        item = {"title": "T", "source": "S", "fetched": 1}
        found = items.links(
            [{**item, "url": "https://n.example/a\x01b"}, {**item, "url": "https://n.example/ok"}],
            10,
        )
        self.assertEqual([link["url"] for link in found], ["https://n.example/ok"])

    def test_none_while_a_source_is_to_be_chosen(self) -> None:
        self.assertEqual(
            source.fetch({**self.request(), "settings": {"sources": []}}), {"setup": "sources"}
        )


class PublishedTest(unittest.TestCase):
    """When a feed says an entry was published, in Unix seconds."""

    def test_moments_as_feeds_write_them(self) -> None:
        cases = {
            ("Sun, 29 Nov 2026 21:41:00 +0100", False),
            ("Sun, 29 Nov 2026 20:41:00 GMT", False),
            ("Sun, 29 Nov 2026 20:41:00 -0000", False),
            ("2026-11-29T21:41:00+01:00", True),
            ("2026-11-29T20:41:00Z", True),
            ("2026-11-29T20:41:00", True),
            ("2026-11-29T21:41:00.706+01:00", True),
        }
        for text, iso in cases:
            self.assertEqual(items.moment(text, iso=iso), EXPECTED, text)

    def test_anything_else_is_none(self) -> None:
        for text in (
            None,
            "",
            "  ",
            "gestern",
            "32.13.2026",
            5,
            "Sun, 99 Foo 2026",
            "0001-01-01T00:00:00+14:00",
        ):
            self.assertIsNone(items.moment(text, iso=False), text)
            self.assertIsNone(items.moment(text, iso=True), text)

    def test_a_date_before_1970_is_none(self) -> None:
        self.assertIsNone(items.moment("Mon, 01 Jan 1900 00:00:00 GMT", iso=False))
        self.assertIsNone(items.moment("1969-12-31T23:59:59Z", iso=True))
        self.assertEqual(items.moment("1970-01-01T00:00:00Z", iso=True), 0)

    def test_where_a_feed_names_it(self) -> None:
        moment, later = "2026-11-29T20:41:00Z", "2026-11-30T08:00:00Z"
        rss = '<item xmlns:dc="http://purl.org/dc/elements/1.1/"><title>T</title>{}</item>'
        atom = '<entry xmlns="http://www.w3.org/2005/Atom"><title>T</title>{}</entry>'
        cases = {
            rss.format("<pubDate>Sun, 29 Nov 2026 20:41:00 GMT</pubDate>"): EXPECTED,
            rss.format(f"<dc:date>{moment}</dc:date>"): EXPECTED,
            atom.format(f"<updated>{moment}</updated>"): EXPECTED,
            atom.format(f"<published>{moment}</published><updated>{later}</updated>"): EXPECTED,
            rss.format("<pubDate>bald</pubDate>"): None,
            rss.format(""): None,
        }
        for body, expected in cases.items():
            self.assertEqual(published(body), expected, body)


if __name__ == "__main__":
    unittest.main()
