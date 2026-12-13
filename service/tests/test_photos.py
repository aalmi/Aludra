"""Capture data, image sizes, captions and uploaded photos."""

from __future__ import annotations

import datetime
import io
import json
import re
import time
import unittest
from collections.abc import Mapping
from pathlib import Path
from unittest import mock

from service.frame_service import files
from service.frame_service.photos import dimensions, exif
from service.frame_service.photos.details import PhotoDetails
from service.frame_service.photos.ffmpeg import Surroundings
from service.frame_service.photos.images import Converter
from service.frame_service.photos.library import CARD, INTERNAL
from service.frame_service.photos.uploads import Uploads, clean_caption
from service.tests import photo_samples as samples
from service.tests.photo_samples import BERLIN, BERLIN_DEGREES, tiff_block
from tests.lib import fixtures
from tests.lib.jpeg import jpeg_size
from tests.lib.temp import temp_dir

TAKEN = "2024:05:06 10:11:12"
STORED_NAME = re.compile(r"\d{8}-\d{6}-\d{3}-[A-Za-z0-9_-]+\.jpg")


class ReadSizes(io.BytesIO):
    """A file in memory that notes the size of every read."""

    def __init__(self, content: bytes) -> None:
        super().__init__(content)
        self.sizes: list[int] = []

    def read(self, size: int | None = -1) -> bytes:
        self.sizes.append(-1 if size is None else size)
        return super().read(size)


class FileCase(unittest.TestCase):
    """Writes sample files into a temporary directory."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)

    def file(self, content: bytes, name: str = "a.jpg") -> Path:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def exif_of(self, tiff: bytes) -> dict[str, object]:
        return exif.read_exif(self.file(samples.jpeg_file(tiff=tiff)))


class ExifTest(FileCase):
    """Capture time, position and orientation are read from hand-made JPEG files."""

    def test_time_and_position_in_both_byte_orders(self) -> None:
        expected = {"taken": "2024:05:06 10:11", "lat": 52.52, "lon": 13.405}
        for order in ("<", ">"):
            found = self.exif_of(tiff_block(order, taken=TAKEN, position=BERLIN))
            self.assertEqual(found, expected, order)

    def test_south_and_west_are_negative(self) -> None:
        position = ((33, 51, 54.5), "S", (70, 40, 9.0), "W")
        found = self.exif_of(tiff_block(position=position))
        self.assertEqual(found, {"lat": -33.86514, "lon": -70.66917})

    def test_time_of_change_stands_in_for_the_capture_time(self) -> None:
        found = self.exif_of(tiff_block(changed="2023:01:02 03:04:05"))
        self.assertEqual(found, {"taken": "2023:01:02 03:04"})
        found = self.exif_of(tiff_block(taken=TAKEN, changed="2023:01:02 03:04:05"))
        self.assertEqual(found, {"taken": "2024:05:06 10:11"})

    def test_unset_or_malformed_time_is_left_out(self) -> None:
        for taken in ("0000:00:00 00:00:00", "yesterday", "2024-05-06 10:11", "    :  :     :  "):
            self.assertEqual(self.exif_of(tiff_block(taken=taken)), {}, taken)

    def test_implausible_position_is_left_out(self) -> None:
        nowhere = ((0, 0, 0.0), "N", (0, 0, 0.0), "E")
        too_far = ((91, 0, 0.0), "N", (13, 0, 0.0), "E")
        for position in (nowhere, too_far):
            found = self.exif_of(tiff_block(taken=TAKEN, position=position))
            self.assertEqual(found, {"taken": "2024:05:06 10:11"})

    def test_position_without_seconds_base(self) -> None:
        found = self.exif_of(tiff_block(position=BERLIN, seconds_base=0))
        self.assertEqual(found, {"lat": 52.51667, "lon": 13.4})

    def test_exif_behind_another_application_segment(self) -> None:
        other = samples.segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00<x/>")
        content = b"\xff\xd8" + other + samples.exif_segment(tiff_block(taken=TAKEN)) + b"\xff\xd9"
        self.assertEqual(exif.read_exif(self.file(content)), {"taken": "2024:05:06 10:11"})

    def test_files_without_capture_data(self) -> None:
        self.assertEqual(exif.read_exif(self.file(samples.jpeg_file())), {})
        self.assertEqual(exif.read_exif(self.file(samples.png_file(4, 4), "a.png")), {})
        self.assertEqual(exif.read_exif(self.file(b"")), {})
        self.assertEqual(exif.read_exif(self.folder / "missing.jpg"), {})
        self.assertEqual(exif.read_exif(self.folder), {})

    def test_damaged_files(self) -> None:
        whole = samples.jpeg_file(tiff=tiff_block(taken=TAKEN, position=BERLIN))
        start = whole.index(b"Exif")
        for cut in range(start, start + 150, 7):
            found = exif.read_exif(self.file(whole[:cut]))
            self.assertIn(found, ({}, {"taken": "2024:05:06 10:11"}), cut)
        zero_base = tiff_block(taken=TAKEN, position=BERLIN).replace(
            b"\x34\x00\x00\x00\x01\x00\x00\x00", b"\x34\x00\x00\x00\x00\x00\x00\x00"
        )
        self.assertEqual(
            self.exif_of(zero_base), {"taken": "2024:05:06 10:11"}, "the date outlives the place"
        )
        far_pointer = tiff_block(taken=TAKEN)[:4] + b"\xff\xff\xff\x7f"
        self.assertEqual(self.exif_of(far_pointer), {})
        self.assertEqual(self.exif_of(b"II*\x00"), {})

    def test_segment_lengths_and_counts_are_limited(self) -> None:
        exif_data = samples.exif_segment(tiff_block(taken=TAKEN))
        for length in (b"\x00\x00", b"\x00\x01"):  # shorter than the length field itself
            reads = ReadSizes(b"\xff\xd8\xff\xe1" + length + exif_data + bytes(1000))
            self.assertIsNone(exif._exif_block(reads), length)
            self.assertGreaterEqual(min(reads.sizes), 0, "never a read of the whole rest")
        empty = samples.segment(0xFE, b"")
        far_behind = ReadSizes(b"\xff\xd8" + empty * exif.MAX_SEGMENTS + exif_data)
        self.assertIsNone(exif._exif_block(far_behind), "given up after many segments")
        self.assertLessEqual(len(far_behind.sizes), exif.MAX_SEGMENTS + 1)
        near = ReadSizes(b"\xff\xd8" + empty * 10 + exif_data)
        self.assertEqual(exif._exif_block(near), tiff_block(taken=TAKEN))

    def test_orientation(self) -> None:
        for orientation, turned in ((1, False), (3, False), (5, True), (6, True), (8, True)):
            for order in ("<", ">"):
                path = self.file(samples.jpeg_file(tiff=tiff_block(order, orientation=orientation)))
                self.assertEqual(exif.is_turned(path), turned, (orientation, order))
        self.assertFalse(exif.is_turned(self.file(samples.jpeg_file(tiff=tiff_block(taken=TAKEN)))))
        self.assertFalse(exif.is_turned(self.file(samples.jpeg_file())))
        self.assertFalse(exif.is_turned(self.file(b"\xff\xd8\xff\xe1\x00\x10Exif\x00\x00II")))
        self.assertFalse(exif.is_turned(self.folder / "missing.jpg"))


class DimensionsTest(FileCase):
    """Width and height come from the header of the file."""

    def size(self, content: bytes, name: str = "a.bin") -> object:
        return dimensions.image_size(self.file(content, name))

    def test_jpeg(self) -> None:
        self.assertEqual(self.size(samples.jpeg_file(640, 480)), (640, 480))
        self.assertEqual(self.size(samples.jpeg_file(3000, 4000, frame=0xC2)), (3000, 4000))
        with_data = samples.jpeg_file(800, 600, tiff=tiff_block(taken=TAKEN, position=BERLIN))
        self.assertEqual(self.size(with_data), (800, 600))
        padded = with_data.replace(b"\xff\xc0", b"\xff\xff\xff\xc0")
        self.assertEqual(self.size(padded), (800, 600))
        real = fixtures.photo_cache() / "bild1.jpg"
        self.assertEqual(dimensions.image_size(real), jpeg_size(real.read_bytes()))
        self.assertEqual(dimensions.image_size(real), (2400, 1600))

    def test_png_and_gif(self) -> None:
        self.assertEqual(self.size(samples.png_file(1920, 1080)), (1920, 1080))
        self.assertEqual(self.size(samples.gif_file(320, 200)), (320, 200))
        self.assertEqual(self.size(samples.gif_file(1, 65535, b"GIF87a")), (1, 65535))

    def test_webp(self) -> None:
        for chunk in (b"VP8X", b"VP8 ", b"VP8L"):
            self.assertEqual(self.size(samples.webp_file(1200, 800, chunk)), (1200, 800), chunk)
        self.assertEqual(self.size(samples.webp_file(16384, 1, b"VP8X")), (16384, 1))
        self.assertIsNone(self.size(samples.webp_file(10, 10, b"ALPH")))

    def test_converted_files(self) -> None:
        bitmap = self.folder / "source.bmp"
        fixtures.write_bmp(bitmap, 64, 48, seed=7)
        for image_format in ("png", "gif", "jpeg"):
            target = self.folder / f"a.{image_format}"
            fixtures.convert_image(bitmap, target, image_format)
            self.assertEqual(dimensions.image_size(target), (64, 48), image_format)
        self.assertIsNone(dimensions.image_size(bitmap), "BMP is not among the read formats")

    def test_damaged_files(self) -> None:
        damaged = {
            "empty": b"",
            "text": b"BMW is not a picture",
            "png cut off": samples.png_file(10, 10)[:20],
            "gif cut off": samples.gif_file(10, 10)[:8],
            "jpeg without frame": b"\xff\xd8" + samples.segment(0xE0, b"JFIF\x00") + b"\xff\xd9",
            "jpeg cut off in the frame": samples.jpeg_file()[:-17],
            "jpeg with rubbish": samples.JPEG_START + b"\xe0\x00\x04\x00\x00rubbish",
        }
        for name, content in damaged.items():
            self.assertIsNone(self.size(content), name)
        self.assertIsNone(dimensions.image_size(self.folder / "missing.jpg"))
        self.assertIsNone(dimensions.image_size(self.folder))


class CaptionTest(FileCase):
    """Date and place of a photo: what was entered by hand wins over the capture data."""

    def setUp(self) -> None:
        super().setUp()
        self.places = samples.RecordingPlaces(self.folder, "Musterstadt")
        self.details = PhotoDetails(self.folder / "meta", self.places)

    def caption(self, raw: Mapping[str, object], name: str = "a.jpg") -> tuple[str, str, str]:
        """Return (manual date, capture time, place) of an uploaded photo with this metadata."""
        self.file(json.dumps(dict(raw)).encode(), f"meta/{name}.json")
        self.details.clear()
        found = self.details.caption((INTERNAL, str(self.folder / "photos" / name)), wait_s=0.5)
        taken = time.strftime("%Y-%m-%d %H:%M", found.taken) if found.taken else ""
        return str(found.manual_date or ""), taken, found.place

    def test_manual_date_wins(self) -> None:
        raw = {"taken": "2024:05:06 10:11", "date": "2020-02-29", "place": "Berlin"}
        self.assertEqual(self.caption(raw), ("2020-02-29", "", "Berlin"))
        self.assertEqual(self.places.asked, [])

    def test_capture_time(self) -> None:
        self.assertEqual(self.caption({"taken": "2024:05:06 10:11"}), ("", "2024-05-06 10:11", ""))
        self.assertEqual(self.caption({}), ("", "", ""))

    def test_day_is_the_one_recorded(self) -> None:
        # Shortly after midnight in the summer: reckoned back from the moment with the offset
        # of the winter it would be the day before.
        raw = {"taken": "2024:07:01 00:30"}
        self.file(json.dumps(raw).encode(), "meta/a.jpg.json")
        photo = (INTERNAL, str(self.folder / "photos" / "a.jpg"))
        self.assertEqual(self.details.caption(photo, wait_s=0).day(), "2024-07-01")
        self.file(json.dumps({**raw, "date": "2020-02-29"}).encode(), "meta/a.jpg.json")
        self.details.clear()
        self.assertEqual(self.details.caption(photo, wait_s=0).day(), "2020-02-29")
        self.file(b"{}", "meta/a.jpg.json")
        self.details.clear()
        self.assertIsNone(self.details.caption(photo, wait_s=0).day())

    def test_invalid_values(self) -> None:
        raw: dict[str, object] = {"taken": "2024:05:06 10:11", "date": "31.12.2024"}
        self.assertEqual(self.caption(raw), ("", "2024-05-06 10:11", ""))
        for taken in ("2024:13:01 10:00", "2024:02:30 10:00", "soon", 5, ["x"]):
            self.assertEqual(self.caption({"taken": taken}), ("", "", ""), taken)
        self.assertEqual(self.caption({"date": 20240101}), ("", "", ""))

    def test_place_from_position(self) -> None:
        raw: dict[str, object] = {"lat": 52.52, "lon": 13.405}
        self.assertEqual(self.caption(raw), ("", "", "Musterstadt"))
        self.assertEqual(self.places.asked, [(52.52, 13.405, 0.5)])
        self.assertEqual(self.caption({**raw, "place": "At home"})[2], "At home")
        self.assertEqual(len(self.places.asked), 1, "a place entered by hand needs no lookup")
        for broken in ({"lat": 52.52}, {"lat": "north", "lon": 1}, {"lat": None, "lon": 1}):
            self.assertEqual(self.caption(broken)[2], "", broken)

    def test_photo_on_the_card(self) -> None:
        content = samples.jpeg_file(tiff=tiff_block(taken=TAKEN, position=BERLIN))
        photo = (CARD, str(self.file(content, "card/b.JPG")))
        found = self.details.caption(photo)
        self.assertEqual(found.manual_date, None)
        self.assertEqual(
            time.strftime("%d.%m.%Y %H:%M", found.taken or time.gmtime(0)), "06.05.2024 10:11"
        )
        self.assertEqual(found.place, "Musterstadt")
        self.assertEqual(self.places.asked[0][:2], BERLIN_DEGREES)
        other = (CARD, str(self.file(content, "card/c.png")))
        self.assertEqual(self.details.raw(other), self.details.raw(photo), "the name tells nothing")
        heic = (CARD, str(samples.HEIC_CAPTURE))
        self.assertEqual(self.details.caption(heic).place, "Musterstadt", "HEIC as from a phone")

    def test_raw_data_is_kept_until_cleared(self) -> None:
        photo = (INTERNAL, str(self.folder / "photos" / "a.jpg"))
        self.file(b'{"place": "A"}', "meta/a.jpg.json")
        self.assertEqual(self.details.raw(photo), {"place": "A"})
        self.file(b'{"place": "B"}', "meta/a.jpg.json")
        self.assertEqual(self.details.raw(photo), {"place": "A"})
        self.details.clear()
        self.assertEqual(self.details.raw(photo), {"place": "B"})

    def test_size_of_the_upright_picture(self) -> None:
        upright = self.file(samples.jpeg_file(640, 480, tiff_block(orientation=1)), "u.jpg")
        turned = self.file(samples.jpeg_file(640, 480, tiff_block(orientation=6)), "t.jpeg")
        self.assertEqual(self.details.size((CARD, str(upright))), (640, 480))
        self.assertEqual(self.details.size((CARD, str(turned))), (480, 640))
        self.assertEqual(self.details.size((CARD, str(self.file(samples.png_file(3, 5))))), (3, 5))
        self.assertIsNone(self.details.size((CARD, str(self.folder / "missing.jpg"))))


class UploadsTest(FileCase):
    """An upload becomes a photo, a thumbnail and a metadata file. Names are never paths."""

    def setUp(self) -> None:
        super().setUp()
        (self.folder / "run").mkdir()
        self.paths = samples.paths_below(self.folder)
        window = samples.open_window()
        converter = Converter(self.paths.temporary, window, Surroundings(False))
        self.uploads = Uploads(self.paths, samples.SIZES, converter, window)

    def received(self, tiff: bytes = b"") -> Path:
        jpeg = (fixtures.photo_cache() / "bild1.jpg").read_bytes()
        return self.file(samples.with_exif(jpeg, tiff) if tiff else jpeg, "run/upload-1.jpg")

    def metadata(self, name: str) -> dict[str, object]:
        content: dict[str, object] = json.loads((self.paths.metadata / f"{name}.json").read_text())
        return content

    def stored(self, received: Path, name: str) -> str:
        """Store an upload and return its new name. The test fails if it was refused."""
        new_name = self.uploads.store(received, name)
        if new_name is None:
            self.fail(f"upload {name!r} was refused")
        return new_name

    def test_store(self) -> None:
        tiff = tiff_block(taken=TAKEN, position=BERLIN)
        name = self.stored(self.received(tiff), "Mein Urlaub (1)!.JPG")
        self.assertRegex(name, r"^\d{8}-\d{6}-\d{3}-Mein-Urlaub-1\.jpg$")
        photo = (self.paths.internal_photos / name).read_bytes()
        thumbnail = (self.paths.thumbnails / name).read_bytes()
        self.assertEqual((max(jpeg_size(photo)), max(jpeg_size(thumbnail))), (1600, 320))
        expected = {"taken": "2024:05:06 10:11", "lat": 52.52, "lon": 13.405}
        self.assertEqual(self.metadata(name), expected, "the capture data and no caption")
        folders = (self.paths.internal_photos, self.paths.thumbnails, self.paths.metadata)
        self.assertEqual([p.name for folder in folders for p in folder.glob(".*")], [])
        self.assertEqual(list(self.paths.temporary.glob("converter-*")), [])

    def test_store_without_capture_data(self) -> None:
        name = self.stored(self.received(), "../../etc/passwd.jpg")
        self.assertTrue(name.endswith("-passwd.jpg"), name)
        self.assertFalse(self.paths.metadata.exists(), "nothing known, no metadata file")
        other = self.stored(self.received(), "\u00a7\u00a7\u00a7.jpg")
        self.assertTrue(other.endswith("-photo.jpg"), other)
        self.assertNotEqual(self.stored(self.received(), "\u00a7\u00a7\u00a7.jpg"), other)
        long_name = self.stored(self.received(), "x" * 300 + ".jpg")
        self.assertTrue(STORED_NAME.fullmatch(long_name) and len(long_name) < 90, long_name)

    def test_store_refuses_what_is_no_image(self) -> None:
        playlist = self.file(b"#EXTM3U\nhttp://127.0.0.1/x\n", "run/upload-2.jpg")
        self.assertIsNone(self.uploads.store(playlist, "list.jpg"))
        left = [path for path in self.paths.data.rglob("*") if path.is_file()]
        self.assertEqual(left, [])

    def test_label(self) -> None:
        name = self.stored(self.received(tiff_block(taken=TAKEN)), "a.jpg")
        self.assertEqual(self.uploads.label([name], "  Berlin \n Mitte ", " 2024-02-29 "), 1)
        expected = {
            "taken": "2024:05:06 10:11",
            "place": "Berlin Mitte",
            "date": "2024-02-29",
        }
        self.assertEqual(self.metadata(name), expected)
        self.assertEqual(self.uploads.label([name], "x" * 200, "2023-02-29"), 1)
        self.assertEqual(self.metadata(name), {"taken": "2024:05:06 10:11", "place": "x" * 80})
        self.assertEqual(self.uploads.label([name], None, "2021-03-04"), 1, "None keeps the place")
        expected = {"taken": "2024:05:06 10:11", "place": "x" * 80, "date": "2021-03-04"}
        self.assertEqual(self.metadata(name), expected)
        self.assertEqual(self.uploads.label([name], "Kiel", None), 1, "None keeps the date")
        expected = {"taken": "2024:05:06 10:11", "place": "Kiel", "date": "2021-03-04"}
        self.assertEqual(self.metadata(name), expected)
        self.assertEqual(self.uploads.label([name], None, None), 1)
        self.assertEqual(self.metadata(name), expected)
        self.assertEqual(self.uploads.label([name], "", ""), 1)
        self.assertEqual(self.metadata(name), {"taken": "2024:05:06 10:11"})
        self.assertEqual(list(self.paths.metadata.glob(".*")), [])

    def test_names_that_are_paths_are_ignored(self) -> None:
        name = self.stored(self.received(), "a.jpg")
        outside = self.file(samples.JPEG_START, "data/secret.jpg")
        elsewhere = self.file(samples.JPEG_START, "elsewhere.jpg")
        names = ["../secret.jpg", str(elsewhere), f"./{name}", f"../photos/{name}", "", 5, None]
        names += ["missing.jpg", ".hidden.jpg", "a\n.jpg", "a.png"]
        self.assertEqual(self.uploads.label(names, "Berlin", "2024-01-01"), 0)
        self.assertEqual(list(self.paths.metadata.iterdir()), [])
        self.assertEqual(self.uploads.delete(names), 0)
        self.assertTrue(outside.exists() and elsewhere.exists())
        self.assertTrue((self.paths.internal_photos / name).exists())

    def test_delete(self) -> None:
        first = self.stored(self.received(), "a.jpg")
        self.uploads.label([first], "Berlin", "")
        second = self.stored(self.received(), "b.jpg")
        with mock.patch.object(files, "sync_directory") as flushed:
            self.assertEqual(self.uploads.delete(["missing.jpg"]), 0)
            self.assertEqual(flushed.call_count, 0, "nothing deleted, nothing to flush")
            self.assertEqual(self.uploads.delete([first, first, "missing.jpg"]), 1)
        folders = {call.args[0] for call in flushed.call_args_list}
        expected = {self.paths.internal_photos, self.paths.thumbnails, self.paths.metadata}
        self.assertEqual(folders, expected, "the deletion survives a power cut")
        left = sorted(path.name for path in self.paths.data.rglob("*") if path.is_file())
        self.assertEqual(left, [second, second])

    def test_clean_caption(self) -> None:
        self.assertEqual(clean_caption(" a\tb\n c ", "2024-12-31"), ("a b c", "2024-12-31"))
        self.assertEqual(clean_caption(None, None), ("", ""))
        self.assertEqual(clean_caption(5, datetime.date(2024, 1, 2)), ("5", "2024-01-02"))
        for date in ("2024-13-01", "tomorrow", "2024-01-01\n2", "20240101x"):
            self.assertEqual(clean_caption("", date), ("", ""), date)
