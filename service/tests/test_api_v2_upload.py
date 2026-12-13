"""Contract test of API version 2, third part: adding a photo.

`POST /api/v2/photos` with its checks: size, kind by content,
room on the device, and a file name from outside that never becomes a path.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlencode

from service.frame_service.photos.library import INTERNAL_NAME
from service.tests import photo_samples as samples
from service.tests.api_support import ApiCase
from tests.lib import fixtures
from tests.lib.jpeg import jpeg_size

BODY_TYPE = {"Content-Type": "application/octet-stream"}
MEBIBYTE = 1024 * 1024


class UploadCase(ApiCase):
    """Helpers shared by the tests of this file."""

    def photo(self) -> bytes:
        return (self.stack.data_dir / "card/bild1.jpg").read_bytes()

    def upload(
        self,
        body: bytes,
        query: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any]:
        path = "/api/v2/photos" + ("?" + urlencode(query) if query else "")
        sent = {"Origin": f"http://{self.client.authority}", **(headers or BODY_TYPE)}
        status, _, data = self.client.request("POST", path, body, sent)
        return status, json.loads(data)

    def stored(self) -> list[Path]:
        return sorted((self.stack.data_dir / "data/photos").glob("*"))

    def assert_error(self, result: tuple[int, Any], status: int, code: str) -> None:
        self.assertEqual(result[0], status, result)
        self.assertEqual(set(result[1]), {"error"})
        self.assertEqual(result[1]["error"]["code"], code)
        self.assertTrue(result[1]["error"]["message"])

    def internal(self) -> list[dict[str, Any]]:
        listed: list[dict[str, Any]] = self.get("/api/v2/photos")[1]["photos"]
        return [photo for photo in listed if photo["source"] == "internal"]

    def tearDown(self) -> None:
        self.post("/api/v2/photos/delete", {"all": True})


class UploadTest(UploadCase):
    """A photo is stored, shrunk and listed. What is no photo changes nothing."""

    def test_a_photo_is_stored_and_listed(self) -> None:
        before = self.state()["slideshow"]["photos"]
        status, answer = self.upload(self.photo(), {"name": "see.jpg"})
        self.assertEqual((status, set(answer)), (200, {"id"}))
        self.assertRegex(answer["id"], r"^[0-9a-f]{24}$")
        listed = self.internal()
        self.assertEqual([photo["id"] for photo in listed], [answer["id"]])
        self.assertEqual((listed[0]["place"], listed[0]["source"]), (None, "internal"))
        after = self.state()["slideshow"]["photos"]
        self.assertEqual((after["count"], after["internal"]), (before["count"] + 1, 1))
        self.assertGreater(after["revision"], before["revision"])
        status, _, picture = self.raw_get(f"/api/v2/photos/{answer['id']}/image?size=thumb")
        self.assertEqual(status, 200)
        self.assertLessEqual(max(jpeg_size(picture)), 320)
        self.assertLessEqual(max(jpeg_size(self.stored()[0].read_bytes())), 1600)

    def test_an_upload_takes_no_caption(self) -> None:
        # A page loaded before still sends both. Even what was no caption then
        # is no reason to refuse the photo now.
        for caption in ({"place": "Kiel", "date": "2024-05-06"}, {"place": "a\nb", "date": "x"}):
            status, _ = self.upload(self.photo(), {"name": "a.jpg", **caption})
            self.assertEqual(status, 200, caption)
        captions = [(photo["place"], photo["taken"], photo["day"]) for photo in self.internal()]
        self.assertEqual(captions, [(None, None, None)] * 2)

    def test_a_name_from_outside_never_becomes_a_path(self) -> None:
        names = ("../../etc/passwd.jpg", "/var/x.jpg", "a\\b.JPG", "Größe & Maß.jpeg", ".jpg", "")
        for name in names:
            self.assertEqual(self.upload(self.photo(), {"name": name})[0], 200, name)
        self.assertEqual(self.upload(self.photo())[0], 200)
        stored = self.stored()
        self.assertEqual(len(stored), len(names) + 1)
        for path in stored:
            self.assertIsNotNone(INTERNAL_NAME.fullmatch(path.name), path.name)
        self.assertFalse((self.stack.data_dir / "etc/passwd.jpg").exists())
        self.assertEqual(list((self.stack.data_dir / "data/incoming").glob("*")), [])

    def test_other_formats_are_recognised_by_their_content(self) -> None:
        scratch = self.stack.data_dir / "scratch-formats"
        scratch.mkdir(exist_ok=True)
        fixtures.write_bmp(scratch / "bild.bmp", 320, 200, seed=7)
        fixtures.convert_image(scratch / "bild.bmp", scratch / "bild.png", "png")
        # the name says nothing: a PNG called .txt is a picture, a text called .jpg is none
        status, answer = self.upload((scratch / "bild.png").read_bytes(), {"name": "notiz.txt"})
        self.assertEqual((status, set(answer)), (200, {"id"}))
        width, height = jpeg_size(self.stored()[0].read_bytes())
        self.assertEqual(width * 200, height * 320)  # the picture, whatever size it was stored in

    def test_heic_of_an_iphone(self) -> None:
        if not samples.converter_reads_heic():
            self.skipTest(samples.HEIC_UNREADABLE)
        status, answer = self.upload(samples.HEIC.read_bytes(), {"name": "IMG_0001.HEIC"})
        self.assertEqual((status, set(answer)), (200, {"id"}))
        stored = self.stored()[0].read_bytes()
        self.assertEqual(stored[:3], b"\xff\xd8\xff")
        width, height = jpeg_size(stored)
        self.assertEqual(width * 480, height * 640, "the whole picture, not a part of it")

    def test_what_is_no_image_is_refused(self) -> None:
        playlist = b"#EXTM3U\n#EXT-X-TARGETDURATION:1\nhttp://example.invalid/a.ts\n"
        vector = b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>'
        for body, name in ((b"kein Bild", "bild.jpg"), (playlist, "bild.jpg"), (vector, "b.svg")):
            self.assert_error(self.upload(body, {"name": name}), 415, "not_an_image")
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.internal(), [])

    def test_a_picture_that_cannot_be_stored_is_not_called_no_image(self) -> None:
        blocked = self.stack.data_dir / "data/meta"  # where the capture data would go
        blocked.write_text("a file where the folder should be")
        self.addCleanup(blocked.unlink)
        taken = samples.tiff_block(taken="2024:05:06 10:11:12")
        result = self.upload(samples.with_exif(self.photo(), taken), {"name": "bild.jpg"})
        self.assert_error(result, 500, "store_failed")
        self.assertEqual((self.stored(), self.internal()), ([], []))
        self.assertIn("store upload: ", self.stack.log_path.read_text(encoding="utf-8"))

    def test_refusals_before_anything_is_read(self) -> None:
        self.assert_error(self.upload(b"", {"name": "leer.jpg"}), 400, "empty_file")
        for kind in ("image/jpeg", "application/json", "text/plain"):
            headers = {"Content-Type": kind}
            self.assert_error(self.upload(self.photo(), None, headers), 415, "unsupported_type")
        self.assertEqual(self.stored(), [])

    def test_a_foreign_page_cannot_upload(self) -> None:
        headers = {**BODY_TYPE, "Origin": "http://boese.example"}
        status, _, data = self.client.request("POST", "/api/v2/photos", self.photo(), headers)
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(data)["error"]["code"], "foreign_origin")
        self.assertEqual(self.stored(), [])


class UploadLimitTest(UploadCase):
    """The size limit is named in the state and enforced before the body is read."""

    environment: ClassVar[dict[str, str]] = {
        "ALUDRA_UPLOAD_MAX": str(MEBIBYTE),
    }

    def test_too_large(self) -> None:
        storage = self.state()["device"]["storage"]
        self.assertEqual(storage["upload_max_mb"], 1)
        self.assertEqual(storage["upload_room_mb"], storage["free_mb"] - 500, "less the reserve")
        result = self.upload(b"\xff\xd8\xff" + b"x" * MEBIBYTE, {"name": "gross.jpg"})
        self.assert_error(result, 413, "too_large")
        self.assertIn("1 MB", result[1]["error"]["message"])
        self.assertEqual(self.stored(), [])
        small = self.stack.data_dir / "klein.jpg"
        fixtures.write_jpeg(small, 320, 200, seed=3)
        self.assertEqual(self.upload(small.read_bytes(), {"name": "klein.jpg"})[0], 200)


class UploadWithoutRoomTest(UploadCase):
    """Without room on the device nothing is taken in."""

    environment: ClassVar[dict[str, str]] = {
        "ALUDRA_FREE_MIN": str(10**15),
    }

    def test_storage_full(self) -> None:
        storage = self.state()["device"]["storage"]
        self.assertEqual(storage["upload_room_mb"], 0, "the state says so beforehand")
        self.assertGreater(storage["free_mb"], 0)
        self.assert_error(self.upload(self.photo(), {"name": "a.jpg"}), 507, "storage_full")
        self.assertEqual(self.stored(), [])
