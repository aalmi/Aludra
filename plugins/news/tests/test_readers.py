"""The readers of tagesschau.de and of the feeds against recorded and against hostile answers."""

from __future__ import annotations

import time
from typing import Any

from frame_kit import net

from plugins.news import feeds, pictures, tagesschau
from plugins.news.tests import support
from plugins.news.tests.support import BBC, FRANCE24, HEISE, HOME

PICTURE = "https://s.france24.com/bild.jpg"
FEED_LIMIT = 3_000_000
TAGESSCHAU_LIMIT = 4_000_000
ITEM = f'<item><title>&t;</title><enclosure url="{PICTURE}"/></item>'
# Ten entities, each ten times the one before: 110 bytes of text become a gigabyte.
# The test stops at the fourth level (10 000 characters) so that a failure stays harmless.
LEVELS = "".join(
    f'<!ENTITY {name} "{f"&{previous};" * 10}">' for previous, name in zip("abcdefghi", "bcdefghij")
)
BOMB = f'<!DOCTYPE rss [<!ENTITY a "aaaaaaaaaa">{LEVELS}<!ENTITY t "&d;">]>'
EXTERNAL = '<!DOCTYPE rss [<!ENTITY t SYSTEM "file:///etc/hostname">]>'
PLAIN = '<!DOCTYPE rss [<!ENTITY t "Titel">]>'


def feed(prolog: str, title: str = "&t;") -> str:
    """Return an RSS document with one item. `prolog` goes in front of the root element."""
    item = ITEM.replace("&t;", title)
    return f'<?xml version="1.0"?>{prolog}<rss><channel>{item}</channel></rss>'


def entry(body: str) -> bytes:
    """Return an RSS document with one item that has this content."""
    return f'<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item>{body}</item></channel></rss>'.encode()


class FeedTest(support.NewsCase):
    """Feeds are foreign data: nothing in them may make the parser explode."""

    def read(self, document: bytes) -> list[dict[str, Any]]:
        self.net.answers[HEISE] = document
        return feeds.read(HEISE, pictures=True, limit_bytes=FEED_LIMIT)

    def assert_refused(self, document: bytes) -> None:
        started = time.monotonic()
        with self.assertRaises(ValueError):
            self.read(document)
        self.assertLess(time.monotonic() - started, 10)

    def test_documents_with_a_dtd_are_refused(self) -> None:
        self.assert_refused(feed(BOMB).encode())
        self.assert_refused(feed(EXTERNAL).encode())
        self.assert_refused(feed(PLAIN).encode())

    def test_dtd_behind_comments_and_instructions_is_refused(self) -> None:
        prolog = "<!-- a <!DOCTYPE in a comment --> <?style x?>\n" + PLAIN
        self.assert_refused(("\ufeff" + feed(prolog)).encode())

    def test_doctype_quoted_in_the_text_is_no_definition(self) -> None:
        # The title is HTML. Quoted in it, the definition is escaped once more.
        title = "<![CDATA[Seite mit &lt;!DOCTYPE html&gt;]]>"
        document = feed("<!-- comment -->", title).encode()
        self.assertEqual(self.read(document)[0]["title"], "Seite mit <!DOCTYPE html>")

    def test_dtd_in_other_bytes_is_refused(self) -> None:
        utf16 = feed(BOMB).replace('"1.0"', '"1.0" encoding="UTF-16"').encode("utf-16")
        self.assert_refused(utf16)
        declaration = b'<?xml version="1.0" encoding="cp037"?>'
        ebcdic = declaration + feed(BOMB).split("?>", 1)[1].encode("cp037")
        with self.assertRaises((ValueError, SyntaxError)):  # ParseError is a SyntaxError
            self.read(ebcdic)

    def test_character_references_stay_readable(self) -> None:
        document = feed("", "Stra&#223;e &amp; Co. &amp;lt;!DOCTYPE html&amp;gt;").encode()
        self.assertEqual(self.read(document)[0]["title"], "Straße & Co. <!DOCTYPE html>")

    def test_feed_in_latin_1(self) -> None:
        latin = feed("", "Grüße").replace('"1.0"', '"1.0" encoding="ISO-8859-1"')
        self.assertEqual(self.read(latin.encode("latin-1"))[0]["title"], "Grüße")

    def test_recorded_feed_of_heise(self) -> None:
        items = feeds.read(HEISE, pictures=True, limit_bytes=FEED_LIMIT)
        self.assertEqual(len(items), 3)
        # The feed names a preview 450 wide. The same address serves the larger sizes.
        picture = "/q80//imgs/18/9/0/0/0/0/0/1/beispiel-fahrplan-offene-daten-0000000000000001.png"
        self.assertEqual(
            items[0],
            {
                "title": "Beispielstadt stellt Fahrpläne als offene Daten bereit",
                "topline": None,
                "text": "Die Verkehrsbetriebe von Beispielstadt veröffentlichen ihre Fahrpläne "
                "künftig als offene Daten. Entwickler können sie ohne Anmeldung abrufen.",
                "credit": None,
                "breaking": False,
                "url": "https://www.heise.de/news/beispiel-Beispielstadt-stellt-Fahrplaene-als-"
                "offene-Daten-bereit-9000001.html?wt_mc=rss.red.ho.top-news.atom.beitrag.beitrag",
                "published": 1782287760,  # <published>2026-06-24T09:56:00+02:00
                "image": None,
                "image_large": None,
                "image_aspect": None,
                "image_large_aspect": None,
                "image_url": "https://www.heise.de/scale/geometry/640" + picture,
                "image_large_url": "https://www.heise.de/scale/geometry/1024" + picture,
            },
        )

    def test_recorded_feed_of_the_bbc(self) -> None:
        items = feeds.read(BBC, pictures=True, limit_bytes=FEED_LIMIT)
        self.assertEqual(len(items), 3)
        picture = "/cpsprodpb/0001/live/beispiel-0001.png"
        self.assertEqual(items[0]["image_url"], "https://ichef.bbci.co.uk/ace/ws/640" + picture)
        self.assertEqual(
            items[0]["image_large_url"], "https://ichef.bbci.co.uk/ace/ws/1024" + picture
        )
        self.assertTrue(items[0]["title"].startswith("المكتبة العامة"))
        self.assertTrue(items[0]["text"].startswith("أعلنت إدارة المكتبة"))
        self.assertTrue(items[0]["url"].startswith("https://www.bbc.com/arabic/"))

    def test_recorded_feed_of_france_24(self) -> None:
        items = feeds.read(FRANCE24, pictures=True, limit_bytes=FEED_LIMIT)
        self.assertEqual(len(items), 3)
        picture = (
            "https://s.france24.com/media/display/beispiel-0001/w:1024/p:16x9/beispiel-0001.jpg"
        )
        self.assertEqual(items[0]["image_url"], picture)
        self.assertEqual(items[0]["image_large_url"], picture)
        self.assertTrue(items[0]["text"].startswith("افتُتح مهرجان القراءة"))

    def test_where_the_picture_is_looked_for(self) -> None:
        cases = {
            '<media:thumbnail url="https://a.example/1.jpg"/>': "https://a.example/1.jpg",
            '<media:content url="https://a.example/2.jpg"/>': "https://a.example/2.jpg",
            '<enclosure url="https://a.example/3.jpg"/>': "https://a.example/3.jpg",
            '<media:thumbnail/><enclosure url="https://a.example/4.jpg"/>': "https://a.example/4.jpg",
            "<description>&lt;img alt='x' src='https://a.example/5.jpg?a=1&amp;amp;b=2'&gt;"
            "</description>": "https://a.example/5.jpg?a=1&b=2",
        }
        for body, picture in cases.items():
            with self.subTest(body=body):
                items = self.read(entry("<title>Titel</title>" + body))
                self.assertEqual([item["image_url"] for item in items], [picture])

    def test_attachments_that_say_they_are_no_picture_are_passed_over(self) -> None:
        cases = {
            '<enclosure url="https://a.example/1.mp3" type="audio/mpeg"/>'
            '<enclosure url="https://a.example/1.jpg" type="image/jpeg"/>': "https://a.example/1.jpg",
            '<media:content url="https://a.example/2.mp4" medium="video"/>'
            '<media:thumbnail url="https://a.example/2.jpg"/>': "https://a.example/2.jpg",
            '<media:content url="https://a.example/3.mp4" type="video/mp4"/>'
            '<media:content url="https://a.example/3.jpg" medium="image"/>': "https://a.example/3.jpg",
        }
        for body, picture in cases.items():
            with self.subTest(body=body):
                items = self.read(entry("<title>Titel</title>" + body))
                self.assertEqual([item["image_url"] for item in items], [picture])
        sound_only = (
            '<title>Podcast</title><enclosure url="https://a.example/4.mp3" type="audio/mpeg"/>'
        )
        self.assertEqual(self.read(entry(sound_only)), [])

    def test_overly_long_picture_addresses_are_refused(self) -> None:
        longest = "https://a.example/" + "a" * (pictures.ADDRESS_LENGTH_MAX - 22) + ".jpg"
        for address, kept in ((longest, True), (longest + "x", False)):
            with self.subTest(length=len(address)):
                body = f'<title>Titel</title><enclosure url="{address}"/>'
                self.assertEqual(len(self.read(entry(body))), int(kept))

    def test_entries_without_title_or_encrypted_picture_are_left_out(self) -> None:
        bodies = (
            '<enclosure url="https://a.example/1.jpg"/>',
            "<title>Ohne Bild</title>",
            '<title>Unverschlüsselt</title><enclosure url="http://a.example/1.jpg"/>',
            '<title>Dieser Rechner</title><enclosure url="http://127.0.0.1/1.jpg"/>',
            '<title>Datei</title><enclosure url="file:///etc/passwd"/>',
        )
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(self.read(entry(body)), [])

    def test_limits_of_the_texts(self) -> None:
        body = f"<title>{'T' * 300}</title><description>{'x ' * 400}</description>"
        item = self.read(entry(body + f'<enclosure url="{PICTURE}"/>'))[0]
        self.assertEqual(len(item["title"]), 200)
        self.assertEqual(len(item["text"]), 400)

    def test_text_loses_markup_and_blanks(self) -> None:
        text = "&lt;p&gt;Erster &lt;b&gt;Satz&lt;/b&gt;.&lt;/p&gt;\n &amp;amp; mehr"
        body = f"<title> Ein\n  Titel </title><description>{text}</description>"
        item = self.read(entry(body + f'<enclosure url="{PICTURE}"/>'))[0]
        self.assertEqual(item["title"], "Ein Titel")
        self.assertEqual(item["text"], "Erster Satz . & mehr")

    def test_title_loses_markup_and_entities_like_the_text(self) -> None:
        title = (
            "&lt;b&gt;Eilmeldung:&lt;/b&gt; Wahl &amp;amp; Folgen &amp;#8211; Stand&amp;nbsp;heute"
        )
        body = f'<title>{title}</title><enclosure url="{PICTURE}"/>'
        item = self.read(entry(body))[0]
        self.assertEqual(item["title"], "Eilmeldung: Wahl & Folgen \u2013 Stand heute")

    def test_title_keeps_what_only_looks_like_a_tag(self) -> None:
        titles = {
            "std::vector&lt;int&gt; wird schneller": "std::vector<int> wird schneller",
            "Wenn a &lt; b und b &gt; c": "Wenn a < b und b > c",
            "&lt;I&gt;Kursiv&lt;/I&gt; und &lt;T&gt;": "Kursiv und <T>",
            '&lt;a href="https://a.example/"&gt;Verweis&lt;/a&gt; &lt;br/&gt;': "Verweis",
            "Map&lt;String, List&lt;int&gt;&gt;": "Map<String, List<int>>",
        }
        for title, expected in titles.items():
            body = f'<title>{title}</title><enclosure url="{PICTURE}"/>'
            self.assertEqual(self.read(entry(body))[0]["title"], expected)

    def test_title_of_markup_only_counts_as_none(self) -> None:
        body = f'<title>&lt;br/&gt; </title><enclosure url="{PICTURE}"/>'
        self.assertEqual(self.read(entry(body)), [])

    def test_markup_that_never_closes_costs_no_more_than_good_text(self) -> None:
        text = "&lt;" * 300_000 + "&lt;img " * 100_000
        body = f"<title>Titel</title><description>{text}</description>"
        started = time.monotonic()
        item = self.read(entry(body + f'<enclosure url="{PICTURE}"/>'))[0]
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(len(item["text"]), 400)

    def test_only_the_first_entries_are_read(self) -> None:
        items = "".join(
            f'<item><title>{n}</title><enclosure url="{PICTURE}"/></item>' for n in range(150)
        )
        found = self.read(f"<rss><channel>{items}</channel></rss>".encode())
        self.assertEqual(len(found), feeds.ENTRIES_MAX)

    def test_answer_over_the_size_limit_is_refused(self) -> None:
        with self.assertRaises(net.FetchError):
            self.read(b"<rss>" + b" " * FEED_LIMIT + b"</rss>")


class TagesschauTest(support.NewsCase):
    """The reader of tagesschau.de picks the right pictures and survives odd entries."""

    def read(self, *entries: Any) -> list[dict[str, Any]]:
        self.net.answers[HOME] = support.tagesschau_answer(list(entries))
        return tagesschau.read(HOME, None, TAGESSCHAU_LIMIT)

    def variants(self, **variants: Any) -> dict[str, Any]:
        named = {"16x9-" + size[1:]: address for size, address in variants.items()}
        return support.tagesschau_entry(1, teaserImage={"imageVariants": named})

    def test_picture_sizes_in_order_of_preference(self) -> None:
        small, middle, large = (f"https://images.tagesschau.de/{n}.jpg" for n in "abc")
        cases = (
            ({"w640": small, "w512": middle, "w1280": large, "w960": middle}, small, large),
            ({"w512": small, "w384": middle, "w960": large}, small, large),
            ({"w384": small}, small, small),
            (
                {"w640": small, "w1280": "http://images.tagesschau.de/c.jpg", "w960": large},
                small,
                small,
            ),
            ({"w640": small, "w1280": 7}, small, small),
        )
        for variants, image, image_large in cases:
            with self.subTest(variants=variants):
                item = self.read(self.variants(**variants))[0]
                self.assertEqual((item["image_url"], item["image_large_url"]), (image, image_large))

    def test_entries_without_title_or_usable_picture_are_left_out(self) -> None:
        entries = (
            support.tagesschau_entry(1, title="  "),
            support.tagesschau_entry(2, title=None),
            support.tagesschau_entry(3, teaserImage=None),
            support.tagesschau_entry(4, teaserImage={"imageVariants": []}),
            self.variants(w640="http://images.tagesschau.de/a.jpg"),
            self.variants(w256="https://images.tagesschau.de/a.jpg"),
            self.variants(w640=["https://images.tagesschau.de/a.jpg"]),
            self.variants(w640="https://images.tagesschau.de/" + "a" * 500 + ".jpg"),
        )
        self.assertEqual(
            self.read(*entries, support.tagesschau_entry(9)), self.read(support.tagesschau_entry(9))
        )
        self.assertEqual(len(self.read(*entries, support.tagesschau_entry(9))), 1)

    def test_missing_and_wrong_fields_become_none(self) -> None:
        odd = support.tagesschau_entry(1, topline=5, firstSentence=" ", breakingNews="ja")
        odd["teaserImage"]["copyright"] = {"x": 1}
        item = self.read(odd)[0]
        self.assertEqual(
            (item["topline"], item["text"], item["credit"], item["breaking"]),
            (None, None, None, False),
        )

    def test_limits_of_the_texts(self) -> None:
        long = support.tagesschau_entry(
            1, title="T" * 300, topline="D" * 300, firstSentence="S" * 900
        )
        long["teaserImage"]["copyright"] = "C" * 300
        item = self.read(long)[0]
        lengths = [len(item[key]) for key in ("title", "topline", "text", "credit")]
        self.assertEqual(lengths, [160, 80, 400, 60])

    def test_breaking_news_come_first_in_the_headlines(self) -> None:
        entries = [
            support.tagesschau_entry(number, breakingNews=number in (2, 4)) for number in range(5)
        ]
        self.net.answers[HOME] = support.tagesschau_answer(entries)
        titles = [
            item["title"][-1] for item in tagesschau.read(HOME, "breaking_first", TAGESSCHAU_LIMIT)
        ]
        self.assertEqual(titles, ["2", "4", "0", "1", "3"])

    def test_finance_reports_come_first_in_the_markets(self) -> None:
        finance = "https://www.tagesschau.de/wirtschaft/finanzen/marktbericht-{}.html"
        entries = [
            support.tagesschau_entry(number, shareURL=finance.format(number))
            if number in (1, 3)
            else support.tagesschau_entry(number)
            for number in range(4)
        ]
        entries.append(support.tagesschau_entry(4, shareURL=None))
        self.net.answers[HOME] = support.tagesschau_answer(entries)
        items = tagesschau.read(HOME, "finance_first", TAGESSCHAU_LIMIT)
        self.assertEqual([item["title"][-1] for item in items], ["1", "3", "0", "2", "4"])
        self.assertEqual(items[0]["url"], finance.format(1), "the address of the report is kept")
        self.assertIsNone(items[-1]["url"])
