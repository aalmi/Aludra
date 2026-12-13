"""Own sources: feeds at addresses the user enters, read as text, and their check before storing."""

from __future__ import annotations

from typing import Any

from frame_kit import net

from plugins.news import catalog, checking, own, source
from plugins.news.tests import support
from tests.lib import plugin_testing

ADDRESS = "https://blog.example.org/feed.xml"
OTHER = "https://news.example.net/rss"
PICTURE = "https://pictures.example.org/p.jpg"


def feed(count: int, title: str = "Mein Blog", name: str = "Beitrag") -> bytes:
    """Return an RSS feed with a title and `count` items, each with a picture and a link."""
    item = (
        "<item><title>{name} {number}</title><description>Text {number}</description>"
        "<link>https://blog.example.org/{number}</link>"
        f'<enclosure url="{PICTURE}" type="image/jpeg"/>'
        f'<media:thumbnail url="{PICTURE}"/></item>'
    )
    items = "".join(item.format(name=name, number=number) for number in range(count))
    head = '<rss xmlns:media="http://search.yahoo.com/mrss/"><channel>'
    return f"{head}<title>{title}</title>{items}</channel></rss>".encode()


def atom(count: int) -> bytes:
    """Return an Atom feed with `count` entries."""
    entries = "".join(
        f'<entry><title>Eintrag {number}</title><link href="https://n.example.net/{number}"/></entry>'
        for number in range(count)
    )
    return f'<feed xmlns="http://www.w3.org/2005/Atom"><title>Netz</title>{entries}</feed>'.encode()


def entry(address: str = ADDRESS, name: str = "", language: str = "en") -> dict[str, str]:
    """Return an entry of `own_sources`."""
    return {"address": address, "name": name, "language": language}


class OwnSources(support.NewsCase):
    """What the plugin makes of the entries of `own_sources`."""

    def setUp(self) -> None:
        """Let the own feeds answer besides the sources of the catalog."""
        super().setUp()
        self.net.answers[ADDRESS] = feed(12)
        self.net.answers[OTHER] = atom(3)

    def own_data(
        self, *entries: dict[str, str], sources: tuple[str, ...] = (), previous: Any = None
    ) -> dict[str, Any]:
        """Return the data with these own sources and only the catalog sources named."""
        request = self.request(own_sources=list(entries), previous=previous)
        request["settings"]["sources"] = support.chosen_sources(*sources)
        self.net.requests.clear()
        result = source.fetch(request)
        data: dict[str, Any] = result["data"]
        return data

    def test_an_own_source_alone_is_enough(self) -> None:
        data = self.own_data(entry(name="Blog"))
        items = data["categories"]["headlines"]
        self.assertEqual(len(items), own.ITEMS_MAX, "at most ten items")
        self.assertEqual(items[0]["title"], "Beitrag 0")
        self.assertEqual((items[0]["source"], items[0]["site"]), ("Blog", "blog.example.org"))
        self.assertEqual(items[0]["language"], "en")
        self.assertEqual(items[0]["url"], "https://blog.example.org/0")
        self.assertEqual(data["offered"], ["headlines"])

    def test_linked_on_the_phone_page_as_text_with_the_name_of_the_user(self) -> None:
        request = self.request(own_sources=[entry(name="Blog")])
        request["settings"]["sources"] = []
        links = source.fetch(request)["links"]
        self.assertEqual(len(links), own.ITEMS_MAX)
        self.assertEqual(
            (links[0]["title"], links[0]["source"], links[0]["url"], links[0]["language"]),
            ("Beitrag 0", "Blog", "https://blog.example.org/0", "en"),
        )

    def test_never_a_picture(self) -> None:
        items = self.own_data(entry())["categories"]["headlines"]
        self.assertTrue(all(item["text_only"] for item in items))
        self.assertTrue(all(item["image_url"] is None for item in items), "not even read")
        self.assertEqual(self.net.picture_requests(), [])
        self.assertEqual(support.stored_pictures(self.files_dir), set())

    def test_a_name_left_empty_is_the_host(self) -> None:
        items = self.own_data(entry())["categories"]["headlines"]
        self.assertEqual(items[0]["source"], "blog.example.org")

    def test_own_and_catalog_sources_take_turns(self) -> None:
        data = self.own_data(entry(), sources=("bbc-arabic",))
        feeds = [item["feed"] for item in data["categories"]["headlines"][:4]]
        self.assertEqual(feeds[0], "bbc-arabic")
        self.assertTrue(feeds[1].startswith(own.PREFIX))
        self.assertEqual(len(set(feeds)), 2)

    def test_asked_every_twenty_minutes_like_the_catalog(self) -> None:
        data = self.own_data(entry(), entry(OTHER, language="it"))
        self.assertEqual(sorted(self.net.source_requests()), [ADDRESS, OTHER])
        again = self.own_data(entry(), entry(OTHER, language="it"), previous=data)
        self.assertEqual(self.net.source_requests(), [], "nothing due yet")
        self.assertEqual(again["fetched"], data["fetched"])
        later = support.aged(again, 1200)
        request = self.request(previous=later, own_sources=[entry(), entry(OTHER, language="it")])
        request["settings"]["sources"] = []
        self.net.requests.clear()
        source.fetch(request)
        self.assertEqual(sorted(self.net.source_requests()), [ADDRESS, OTHER])

    def test_a_failing_own_source_keeps_the_others(self) -> None:
        self.net.fail(ADDRESS)
        result = source.fetch(self.request(own_sources=[entry(), entry(OTHER)]))
        items = result["data"]["categories"]["headlines"]
        self.assertTrue(items)
        self.assertTrue(result["incomplete"])

    def test_unusable_entries_are_left_out(self) -> None:
        unusable: list[Any] = [
            "https://blog.example.org/feed.xml",
            entry("http://blog.example.org/feed.xml"),
            entry(language="xx"),
            entry("https://" + "a" * 600 + ".example.org/"),
            {"address": 5, "name": "", "language": "de"},
        ]
        result = source.fetch(self.request(sources=["bbc-arabic"], own_sources=unusable))
        feeds = {item["feed"] for item in result["data"]["categories"]["headlines"]}
        self.assertEqual(feeds, {"bbc-arabic"})

    def test_a_feed_with_a_document_type_definition_is_not_read(self) -> None:
        self.net.answers[ADDRESS] = (
            b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "aaaaaaaaaa">]>'
            b"<rss><channel><item><title>&a;&a;</title></item></channel></rss>"
        )
        result = source.fetch(
            self.request(own_sources=[entry(), entry(OTHER)], sources=["heise-tech"])
        )
        titles = [item["title"] for item in result["data"]["categories"]["headlines"]]
        self.assertTrue(titles and not any("aaaa" in title for title in titles), titles)
        self.assertTrue(result["incomplete"], "the own feed failed, the others stay")

    def test_the_same_address_twice_is_one_source(self) -> None:
        self.assertEqual(len(own.sources({"own_sources": [entry(), entry(name="Zwei")]})), 1)

    def test_another_name_or_language_reads_anew(self) -> None:
        first = own.source(entry(name="Blog"))
        if first is None:
            self.fail("a usable entry")
        for changed in (entry(name="Mein Blog"), entry(name="Blog", language="de")):
            other = own.source(changed)
            self.assertNotEqual(other and other.id, first.id, changed)

    def test_hidden_and_steering_signs_leave_the_name(self) -> None:
        cases = {
            "Mein\u200b Blog\u202e": "Mein Blog",
            "Zeile\neins\tzwei\x07": "Zeile eins zwei",
            "\u202e\u200d": "blog.example.org",
        }
        for name, shown in cases.items():
            found = own.source(entry(name=name))
            self.assertEqual(found and found.operator.name, shown, repr(name))
        long_host = "https://" + "a" * 70 + ".example.org/feed"
        found = own.source(entry(long_host))
        self.assertEqual(found and found.operator.name, "a" * 60)

    def test_a_host_of_the_catalog_counts_in_the_hour_of_its_operator(self) -> None:
        listed = catalog.by_id()["tagesschau-headlines"]
        found = own.source(entry("https://www.tagesschau.de/eigenes.xml", name="Mein Feed"))
        if found is None:
            self.fail("a usable entry")
        self.assertEqual(found.operator.id, listed.operator.id)
        self.assertEqual(found.operator.hourly_limit, listed.operator.hourly_limit)
        self.assertEqual((found.operator.name, found.operator.pictures), ("Mein Feed", False))
        blog = own.source(entry())
        self.assertEqual(blog and blog.operator.hourly_limit, None)

    def test_nothing_chosen_at_all_asks_to_choose(self) -> None:
        request = self.request(own_sources=[])
        request["settings"]["sources"] = []
        self.assertEqual(source.fetch(request), {"setup": "sources"})

    def test_own_ids_never_meet_those_of_the_catalog(self) -> None:
        self.assertFalse(any(s.id.startswith(own.PREFIX) for s in catalog.sources()))


class Check(support.NewsCase):
    """The trial request before an own source is stored."""

    def check(self, given: dict[str, str]) -> dict[str, Any]:
        result: dict[str, Any] = checking.check({"key": own.SETTING, "entry": given})
        return result

    def test_a_feed_passes_with_its_title_as_name(self) -> None:
        self.net.answers[ADDRESS] = feed(2, title="  Mein &amp; Blog  ")
        self.assertEqual(self.check(entry()), {"entry": entry(name="Mein & Blog")})
        self.assertEqual(self.net.requests, [ADDRESS], "one request, no picture")

    def test_a_name_of_the_user_stays(self) -> None:
        self.net.answers[ADDRESS] = feed(2)
        self.assertEqual(self.check(entry(name="Eigenes"))["entry"]["name"], "Eigenes")

    def test_an_atom_feed_passes(self) -> None:
        self.net.answers[OTHER] = atom(1)
        self.assertEqual(self.check(entry(OTHER))["entry"]["name"], "Netz")

    def test_a_title_loses_its_hidden_signs(self) -> None:
        self.net.answers[ADDRESS] = feed(2, title="\u202eMein\u200b\x85 Blog")
        self.assertEqual(self.check(entry())["entry"]["name"], "Mein Blog")
        self.net.answers[ADDRESS] = feed(2, title="\u200f")
        self.assertEqual(self.check(entry())["entry"]["name"], "blog.example.org")

    def test_a_feed_without_title_is_named_by_its_host(self) -> None:
        untitled = b"<rss><channel><item><title>Eins</title></item></channel></rss>"
        self.net.answers[ADDRESS] = untitled
        self.assertEqual(self.check(entry())["entry"]["name"], "blog.example.org")

    def test_what_is_wrong_is_named(self) -> None:
        cases: dict[str, plugin_testing.Answer] = {
            checking.UNREACHABLE: plugin_testing.offline(),
            checking.NOT_ALLOWED: plugin_testing.refused(),
            checking.REDIRECTED: net.RedirectRefused("redirect to another host refused"),
            checking.TOO_LARGE: feed(1) + b" " * own.LIMIT_BYTES,
            checking.NO_FEED: 404,
        }
        for reason, answer in cases.items():
            self.net.answers[ADDRESS] = answer
            self.assertEqual(self.check(entry()), {"refused": reason}, reason)

    def test_what_is_no_feed(self) -> None:
        for document in (
            b"<html><body>Eine Seite</body></html>",
            b'{"news": []}',
            b"<rss><channel><title>Leer</title></channel></rss>",
            b"<rss><channel><item><description>ohne Titel</description></item></channel></rss>",
            b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "a">]><rss><channel>'
            b"<item><title>&a;</title></item></channel></rss>",
            "<rss>\x00</rss>".encode("utf-16"),
        ):
            self.net.answers[ADDRESS] = document
            self.assertEqual(self.check(entry()), {"refused": checking.NO_FEED}, document[:30])

    def test_another_setting_has_no_check(self) -> None:
        with self.assertRaises(ValueError):
            checking.check({"key": "sources", "entry": entry()})
