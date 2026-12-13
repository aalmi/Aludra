"""Pictures of the news: which are downloaded, in what order, within which limits."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import time
from collections import Counter
from collections.abc import Collection
from typing import Any
from unittest import mock

from frame_kit import net

from plugins.news import feeds, pictures, state
from plugins.news.refused import FILE_NAME as REFUSED_FILE
from plugins.news.tests import support
from plugins.news.tests.support import BBC, FRANCE24, HEISE, HOME, SECTIONS
from tests.lib import plugin_testing

# The answers of the sources that show pictures. heise and France 24 show text only since the
# decision of the owner of 08.12.2026: their picture hosts are no longer in `network`.
RECORDINGS = ("tagesschau-homepage.json", "bbc-arabic-rss.xml")
TEXT_ONLY_RECORDINGS = ("heise-top-atom.xml", "france24-arabic-rss.xml")
BBC_NAME = "BBC Arabic"
PICTURE_ADDRESS = re.compile(r"https://[^\"'<> ]+\.(?:jpe?g|png|webp)")
# Headlines shown: 3 small and 3 large of tagesschau and of the BBC.
# The sections of tagesschau name the pictures of its headlines. heise and France 24: none.
DEFAULT_PICTURES = 12


def all_items(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the items of every category."""
    return [item for items in data["categories"].values() for item in items]


def pictured(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the items of sources that show pictures."""
    return [item for item in items if not item["text_only"]]


def bbc(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the items of BBC Arabic."""
    return support.items_of(data, "bbc-arabic")


class EverySourceTest(support.NewsCase):
    """tagesschau and BBC Arabic show their pictures, heise and France 24 text only."""

    def test_items_come_with_a_picture_where_their_source_shows_pictures(self) -> None:
        data = self.data()
        hosts = {net.host_of(address) for address in self.net.picture_requests()}
        self.assertEqual({"images.tagesschau.de", "ichef.bbci.co.uk"}, hosts)
        items = all_items(data)
        self.assertEqual(
            {item["source"] for item in items},
            {"tagesschau", "heise online", "BBC Arabic", "France 24"},
        )
        for item in items:
            text_only = item["source"] in {"heise online", "France 24"}
            self.assertEqual(item["text_only"], text_only, item["source"])
            self.assertEqual(item["image"] is None, text_only, item["source"])

    def test_picture_hosts_of_heise_and_france_24_are_not_in_the_network_of_the_plugin(
        self,
    ) -> None:
        hosts = set(pictures.allowed_hosts())
        self.assertFalse({"heise.cloudimg.io", "s.france24.com"} & hosts)


class AllowedHostsTest(support.NewsCase):
    """Pictures are requested from the hosts of plugin.json and from nowhere else."""

    def test_addresses_a_source_may_name_as_pictures(self) -> None:
        local = "http://127.0.0.1:8000/a.jpg"
        self.assertTrue(pictures.is_address("https://images.example.org/a.jpg"))
        for value in ("http://images.example.org/a.jpg", local, "", None, 7, ["x"]):
            self.assertFalse(pictures.is_address(value), value)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": "1"}):
            self.assertTrue(pictures.is_address(local))
            self.assertFalse(pictures.is_address("http://images.example.org/a.jpg"))

    def test_every_recorded_picture_is_on_a_listed_host(self) -> None:
        hosts = pictures.allowed_hosts()
        for name in RECORDINGS:
            addresses = PICTURE_ADDRESS.findall(support.recorded(name).decode())
            self.assertTrue(addresses, name)
            for address in addresses:
                self.assertTrue(pictures.is_allowed(address, hosts), address)
        france24 = PICTURE_ADDRESS.findall(support.recorded(TEXT_ONLY_RECORDINGS[1]).decode())
        self.assertFalse([a for a in france24 if pictures.is_allowed(a, hosts)])

    def test_names_below_a_listed_domain_need_a_wildcard(self) -> None:
        hosts = ["images.example.org", "*.example.net"]
        allowed = ["https://images.example.org/a.jpg", "https://IMAGES.example.org/a.jpg"]
        allowed += ["https://a.example.net/a.jpg", "https://a.b.example.net/a.jpg"]
        refused = ["https://example.org/a.jpg", "https://x.images.example.org/a.jpg"]
        refused += ["https://example.net/a.jpg", "https://badexample.net/a.jpg"]
        refused += ["https://images.example.org.evil.test/a.jpg", "https://127.0.0.1/a.jpg", "x"]
        self.assertEqual([a for a in allowed if not pictures.is_allowed(a, hosts)], [])
        self.assertEqual([a for a in refused if pictures.is_allowed(a, hosts)], [])

    def test_this_machine_is_allowed_in_test_mode_only(self) -> None:
        self.assertFalse(pictures.is_allowed("http://127.0.0.1:8000/a.jpg", []))
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": "1"}):
            self.assertTrue(pictures.is_allowed("http://127.0.0.1:8000/a.jpg", []))
            self.assertTrue(pictures.is_allowed("http://localhost/a.jpg", []))
            self.assertFalse(pictures.is_allowed("http://192.168.1.1/a.jpg", []))

    def test_picture_on_another_host_is_never_requested(self) -> None:
        self.net.answers[BBC] = support.rss(2, host="pictures.elsewhere.example")
        result = self.fetch()
        self.assertFalse([url for url in self.net.requests if "elsewhere" in url])
        arabic = bbc(result["data"])
        self.assertEqual(
            [(item["image"], item["image_large"]) for item in arabic], [(None, None)] * 2
        )
        self.assertTrue(arabic[0]["image_url"].startswith("https://pictures.elsewhere.example/"))
        self.assertNotIn("incomplete", result)


class DownloadTest(support.NewsCase):
    """What is stored, under which name, and what is refused."""

    def test_name_and_content_of_a_stored_picture(self) -> None:
        item = self.data()["categories"]["headlines"][0]
        digest = hashlib.sha256(item["image_url"].encode()).hexdigest()
        self.assertEqual(item["image"], f"file:{digest[:16]}.jpg")
        path = self.files_dir / item["image"][5:]
        self.assertEqual(path.read_bytes(), support.JPEG)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o644)

    def test_stored_pictures_are_not_downloaded_again(self) -> None:
        data = self.data()
        self.assertEqual(len(self.net.picture_requests()), DEFAULT_PICTURES)
        self.fetch(support.aged(data, 2000))
        self.assertEqual(self.net.picture_requests(), [])

    def test_order_small_of_the_shown_list_then_large_then_the_rest(self) -> None:
        data = self.data(category="world")
        shown = data["categories"]["world"]
        count = len(shown)
        requested = self.net.picture_requests()
        self.assertEqual(requested[:count], [item["image_url"] for item in shown])
        self.assertEqual(requested[count : 2 * count], [item["image_large_url"] for item in shown])
        others = [item for item in pictured(all_items(data)) if item not in shown]
        # The sections of tagesschau share pictures: one already loaded is not asked for again.
        loaded = {item["image_url"] for item in shown}
        rest = {item["image_url"] for item in others} - loaded
        self.assertEqual(set(requested[2 * count :]), rest)
        self.assertTrue(all(item["image_large"] for item in shown))
        self.assertFalse([item for item in others if item["image_large"]])

    def test_a_list_of_both_languages_loads_all_its_large_pictures(self) -> None:
        data = self.data()
        headlines = pictured(data["categories"]["headlines"])
        requested = self.net.picture_requests()
        self.assertEqual(requested[: len(headlines)], [item["image_url"] for item in headlines])
        self.assertEqual({item["language"] for item in headlines}, {"de", "ar"})
        self.assertTrue(all(item["image_large"] for item in headlines))
        on_its_own = self.data(data, category="world")
        self.assertFalse([item for item in bbc(on_its_own) if item["image_large"]])

    def test_answers_that_are_no_pictures_are_refused(self) -> None:
        # The answer came and will be the same next time: no reason to ask again soon.
        refused: tuple[plugin_testing.Answer, ...] = (
            b"<html>Nicht gefunden</html>",
            b"",
            support.SIZELESS_JPEG,
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" + bytes(8),
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" + (40_000).to_bytes(4, "big") * 2,
            b"\xff\xd8\xff" + bytes(pictures.MAX_BYTES),
        )
        # No answer, or one that may be different soon: the run is incomplete.
        failed: tuple[plugin_testing.Answer, ...] = (
            404,
            plugin_testing.offline(),
            TimeoutError(),
        )
        for answer in refused + failed:
            with self.subTest(answer=str(answer)[:30]):
                self.net.pictures = answer
                (self.files_dir / REFUSED_FILE).unlink(missing_ok=True)
                result = self.fetch()
                self.assertEqual(result.get("incomplete", False), answer in failed)
                self.assertFalse([item for item in all_items(result["data"]) if item["image"]])
                self.assertEqual(support.stored_pictures(self.files_dir), set())

    def test_png_and_webp_are_accepted(self) -> None:
        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" + (64).to_bytes(4, "big") * 2
        webp = b"RIFF\x10\x00\x00\x00WEBPVP8 " + bytes(10) + b"\x40\x00\x30\x00"
        for begin in (png, webp):
            with self.subTest(begin=begin):
                self.net.pictures = begin
                result = self.fetch()
                self.assertNotIn("incomplete", result)

    def test_missing_pictures_follow_in_the_next_run(self) -> None:
        self.net.pictures = plugin_testing.offline()
        first = self.fetch()
        self.net.pictures = support.JPEG
        second = self.fetch(first["data"])
        self.assertEqual(self.net.source_requests(), [])
        self.assertNotIn("incomplete", second)
        self.assertTrue(all(item["image"] for item in pictured(all_items(second["data"]))))


class BudgetTest(support.NewsCase):
    """A run stops downloading in time and does not insist on a failing host."""

    def test_no_download_after_three_failures_of_a_host(self) -> None:
        self.net.pictures = plugin_testing.offline()
        result = self.fetch()
        per_host = Counter(net.host_of(address) for address in self.net.picture_requests())
        self.assertGreater(len(per_host), 1)
        self.assertEqual(set(per_host.values()), {3})
        self.assertTrue(result["incomplete"])

    def test_a_failing_host_does_not_keep_the_others_from_loading(self) -> None:
        def bbc_fails(
            url: str, limit_bytes: int, timeout_s: float = 15, redirect_hosts: Collection[str] = ()
        ) -> bytes:
            if net.host_of(url) == "ichef.bbci.co.uk" and url.endswith(support.PICTURE_ENDINGS):
                self.net.requests.append(url)
                raise ValueError("redirect to another host refused")
            return support.FakeNet.download(self.net, url, limit_bytes, timeout_s, redirect_hosts)

        with plugin_testing.network_replaced(bbc_fails):
            result = self.fetch()
        self.assertTrue(result["incomplete"])
        categories = result["data"]["categories"]
        self.assertFalse([item for item in bbc(result["data"]) if item["image"]])
        for category in ("world", "science", "business"):
            self.assertTrue(all(item["image"] for item in categories[category]), category)
        others = [
            item for item in pictured(categories["headlines"]) if item["feed"] != "bbc-arabic"
        ]
        self.assertTrue(all(item["image"] for item in others))

    def test_redirects_may_lead_to_the_listed_hosts(self) -> None:
        seen: list[Collection[str]] = []

        def remember(
            url: str, limit_bytes: int, timeout_s: float = 15, redirect_hosts: Collection[str] = ()
        ) -> bytes:
            if url.endswith(support.PICTURE_ENDINGS):
                seen.append(redirect_hosts)
            return support.FakeNet.download(self.net, url, limit_bytes, timeout_s, redirect_hosts)

        with plugin_testing.network_replaced(remember):
            self.fetch()
        self.assertTrue(seen)
        self.assertEqual({tuple(hosts) for hosts in seen}, {tuple(pictures.allowed_hosts())})

    def test_no_download_starts_after_fifteen_seconds(self) -> None:
        def slow_picture(
            url: str, limit_bytes: int, timeout_s: float = 15, redirect_hosts: Collection[str] = ()
        ) -> bytes:
            if url.endswith(support.PICTURE_ENDINGS):
                self.clock.now += 4
            return support.FakeNet.download(self.net, url, limit_bytes, timeout_s, redirect_hosts)

        with (
            mock.patch.object(time, "monotonic", self.clock.monotonic),
            plugin_testing.network_replaced(slow_picture),
        ):
            result = self.fetch()
        self.assertEqual(len(self.net.picture_requests()), 4)
        self.assertTrue(result["incomplete"])
        stored = [item for item in result["data"]["categories"]["headlines"] if item["image"]]
        self.assertEqual(len(stored), 4, "the small pictures of the shown list first")
        self.assertEqual(len(support.stored_pictures(self.files_dir)), 4)

    def test_pictures_get_a_shorter_time_limit_than_sources(self) -> None:
        limits: dict[str, float] = {}

        def noting(
            url: str, limit_bytes: int, timeout_s: float = 15, redirect_hosts: Collection[str] = ()
        ) -> bytes:
            limits[url] = timeout_s
            return support.FakeNet.download(self.net, url, limit_bytes, timeout_s, redirect_hosts)

        with plugin_testing.network_replaced(noting):
            self.fetch()
        self.assertEqual({limits[url] for url in self.net.picture_requests()}, {10})
        self.assertEqual({limits[url] for url in self.net.source_requests()}, {12})
        # The service ends a run after 30 s: the last source asked answers well before.
        self.assertLessEqual(state.SOURCES_BUDGET_S + feeds.REQUEST_TIMEOUT_S, 24)


class CleanupTest(support.NewsCase):
    """Files nobody refers to disappear. Everything else stays."""

    def test_unused_files_are_deleted_directories_stay(self) -> None:
        (self.files_dir / "0123456789abcdef.jpg").write_bytes(support.JPEG)
        (self.files_dir / ".unfinished").write_bytes(b"x")
        (self.files_dir / "folder").mkdir()
        data = self.data()
        names = support.stored_pictures(self.files_dir)
        used = {
            item[key][5:]
            for item in all_items(data)
            for key in ("image", "image_large")
            if item[key]
        }
        self.assertEqual(names, used | {"folder"})
        self.assertEqual(len(used), DEFAULT_PICTURES)

    def test_pictures_of_news_that_are_gone_are_deleted(self) -> None:
        data = self.data()
        old = {item["image"][5:] for item in bbc(data)}
        self.net.answers[BBC] = support.rss(1, host="ichef.bbci.co.uk")
        new = self.data(support.aged(data, 1500, "bbc-arabic"))
        names = {path.name for path in self.files_dir.iterdir()}
        self.assertFalse(old & names)
        self.assertIn(bbc(new)[0]["image"][5:], names)

    def test_large_pictures_of_a_list_no_longer_shown_are_deleted(self) -> None:
        data = self.data()
        large = {item["image_large"][5:] for item in bbc(data)}
        self.data(data, category="sports")
        self.assertFalse(large & {path.name for path in self.files_dir.iterdir()})

    def test_same_picture_in_several_categories_is_stored_once(self) -> None:
        for feed in (BBC, FRANCE24, HEISE):
            self.net.answers[feed] = b"<rss/>"
        self.net.answers[SECTIONS] = self.net.answers[HOME]
        self.fetch()
        requested = self.net.picture_requests()
        self.assertEqual(len(requested), len(set(requested)))
        self.assertEqual(len(requested), 6)


class RoomTest(support.NewsCase):
    """All pictures together stay below the limit of the plugin's files."""

    def test_downloads_stop_before_the_files_reach_the_limit(self) -> None:
        self.net.pictures = support.JPEG + bytes(1_900_000)
        data = self.fetch(sources=("bbc-arabic", "tagesschau-world"))["data"]
        stored = sum(path.stat().st_size for path in self.files_dir.iterdir() if path.is_file())
        self.assertLessEqual(stored, pictures.STORE_LIMIT_BYTES)
        self.assertGreater(stored, pictures.STORE_LIMIT_BYTES - pictures.MAX_BYTES)
        shown = data["categories"]["headlines"]
        self.assertTrue(all(item["image"] for item in shown), "the shown list comes first")
        self.assertTrue([item for item in all_items(data) if not item["image"]])

    def test_old_pictures_make_room_before_new_ones_load(self) -> None:
        for number in range(6):
            (self.files_dir / f"{number:016x}.jpg").write_bytes(bytes(1_900_000))
        self.data()
        self.assertEqual(len(self.net.picture_requests()), DEFAULT_PICTURES)
