"""Edges of API version 2 that only the tests of version 1 tried before it was removed.

What went wrong at a source stays inside, moments that only look like one are refused, the
small picture of a photo is made once, a link on the card delivers nothing, and the build date
of the system is read with care.
"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path
from typing import Any

from service.frame_service.api_v2.state import software_stamp
from service.tests.api_support import ApiCase
from tests.lib.fixtures import STOCK_KEY
from tests.lib.jpeg import jpeg_size
from tests.lib.temp import temp_dir

SEARCH = "/api/v2/plugins/stocks/search?key=symbols&q=apple"
ALMOST_MOMENTS = (
    "2026-99-99T99:99",
    "2026-11-25T12:34\n",
    "2026-11-25T12:3٤",  # Arabic-Indic digit four
    " 2026-11-25T12:34",
)


class SourceFailureTest(ApiCase):
    """A search answers with a sentence, never with what the source said."""

    def set_key(self, key: str) -> tuple[int, Any]:
        return self.post("/api/v2/plugins/stocks", {"settings": {"key": key}})

    def test_unreadable_answer_of_the_source(self) -> None:
        self.stack.mock.replaced = {"/finnhub/search": b"<html>Wartung</html>"}
        self.addCleanup(self.stack.mock.replaced.clear)
        status, answer, _ = self.get(SEARCH)
        self.assertEqual((status, answer["error"]["code"]), (502, "source_unavailable"))
        self.assertEqual(answer["error"]["message"], "Die Suche braucht eine Internetverbindung.")

    def test_search_without_the_key_it_needs(self) -> None:
        self.assertEqual(self.set_key("")[0], 200)
        self.addCleanup(self.set_key, STOCK_KEY)
        status, answer, _ = self.get(SEARCH)
        self.assertEqual((status, answer["error"]["code"]), (422, "setup"))
        self.assertNotIn("Traceback", answer["error"]["message"])
        self.assertTrue(answer["error"]["message"])


class UnusableBodyTest(ApiCase):
    """A body that is JSON but cannot be stored or answered is refused, not an error 500."""

    def sent(self, path: str, body: bytes) -> tuple[int, str]:
        headers = {"Origin": f"http://{self.client.authority}", "Content-Type": "application/json"}
        status, _, data = self.client.request("POST", path, body, headers)
        return status, json.loads(data)["error"]["code"]

    def test_half_a_character(self) -> None:
        half = b'"a\\ud800b"'
        bodies = {
            "/api/v2/settings": b'{"core": {"place_names": {"service": %s}}}' % half,
            "/api/v2/wifi": b'{"ssid": %s, "password": "geheim-12345"}' % half,
            "/api/v2/photos/caption": b'{"all": true, "place": %s}' % half,
            "/api/v2/plugins/weather": b'{"settings": {%s: 1}}' % half,
        }
        for path, body in bodies.items():
            self.assertEqual(self.sent(path, body), (400, "bad_request"), path)
        self.assertNotIn("Traceback", self.stack.log_path.read_text(encoding="utf-8"))
        self.assertIn("revision", self.state(), "the service lives")

    def test_nesting_deeper_than_python_reads(self) -> None:
        deep = b'{"core": ' + b"[" * 50_000 + b"]" * 50_000 + b"}"
        self.assertEqual(self.sent("/api/v2/settings", deep), (400, "bad_request"))
        self.assertNotIn("Traceback", self.stack.log_path.read_text(encoding="utf-8"))


class ClockTest(ApiCase):
    """Only a real moment in plain digits sets the clock."""

    def test_what_only_looks_like_a_moment(self) -> None:
        for value in ALMOST_MOMENTS:
            status, answer = self.post("/api/v2/clock", {"local": value})
            self.assertEqual((status, answer["error"]["code"]), (400, "invalid_time"), value)
        for value in ("2026-11-25T12:34", "2028-02-29T23:59"):
            self.assertEqual(self.post("/api/v2/clock", {"local": value}), (200, {"ok": True}))


class SmallPictureTest(ApiCase):
    """Every photo is also served small, from the cache after the first time."""

    def small_files(self) -> dict[Path, int]:
        cache = self.stack.data_dir / "data/cache"
        return {path: path.stat().st_mtime_ns for path in sorted(cache.glob("*-k.jpg"))}

    def test_made_once_and_in_the_shape_of_the_photo(self) -> None:
        photos = self.get("/api/v2/photos")[1]["photos"]
        for photo in photos:
            path = f"/api/v2/photos/{photo['id']}/image"
            _, _, large = self.raw_get(path)
            status, headers, small = self.raw_get(path + "?size=card")
            size, small_size = jpeg_size(large), jpeg_size(small)
            self.assertEqual((status, headers["Cache-Control"]), (200, "max-age=600"))
            self.assertEqual(max(small_size), min(640, max(size)))
            self.assertLess(len(small), len(large) / 2)
            self.assertAlmostEqual(size[0] / size[1], small_size[0] / small_size[1], delta=0.02)
        made = self.small_files()
        self.assertGreaterEqual(len(made), len(photos))
        for photo in photos:
            self.raw_get(f"/api/v2/photos/{photo['id']}/image?size=card")
        self.assertEqual(self.small_files(), made)
        cache = [path.name for path in (self.stack.data_dir / "data/cache").iterdir()]
        self.assertEqual([name for name in cache if name.startswith(".") or ".tmp" in name], [])


class LinkOnTheCardTest(ApiCase):
    """A link on the card to a file of the device is no photo. The real photos still come."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Put a link to a secret of the device on the card."""
        secret = data_dir / "data/configuration" / "secret.txt"
        secret.write_text("password=not-for-the-network\n")
        (data_dir / "card" / "secret.jpg").symlink_to(secret)

    def test_link_is_not_delivered(self) -> None:
        photos = self.get("/api/v2/photos")[1]["photos"]
        key = hashlib.sha256(b"card:secret.jpg").hexdigest()[:16]
        self.assertNotIn(key, [photo["id"][:16] for photo in photos])
        status, _, body = self.raw_get(f"/api/v2/photos/{key}{'0' * 8}/image")
        self.assertEqual(status, 404)
        self.assertNotIn(b"not-for-the-network", body)
        for photo in photos:
            self.assertEqual(self.raw_get(f"/api/v2/photos/{photo['id']}/image")[0], 200)


class SoftwareStampTest(unittest.TestCase):
    """The build date shown in the settings comes from a file of the image."""

    def test_stamp(self) -> None:
        folder = temp_dir(self)
        stamp = folder / "version"
        self.assertEqual(software_stamp(stamp), "", "no file: nothing to show")
        stamp.write_text("2026-11-25\n")
        self.assertEqual(software_stamp(stamp), "2026-11-25")
        stamp.write_text("  far too long\na text " + "x" * 300)
        shown = software_stamp(stamp)
        self.assertEqual((len(shown), "\n" in shown), (40, False))
