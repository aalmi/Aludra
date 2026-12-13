"""Capture data of pictures that are no JPEG: HEIF as a phone stores it, PNG, WebP."""

from __future__ import annotations

import io
import struct
import unittest
from unittest import mock

from service.frame_service.photos import exif, exif_containers
from service.frame_service.photos.exif_containers import _Fields
from service.tests import photo_samples as samples
from service.tests.photo_samples import BERLIN, tiff_block
from service.tests.test_photos import FileCase

TAKEN = "2024:05:06 10:11:12"
FOUND = {"taken": "2024:05:06 10:11", "lat": 52.52, "lon": 13.405}
TIFF = tiff_block(taken=TAKEN, position=BERLIN)


class HeifTest(FileCase):
    """The EXIF item of a HEIF file is found through `iinf` and `iloc`, within strict limits."""

    def found(self, content: bytes) -> dict[str, object]:
        return exif.read_exif(self.file(content, "a.heic"))

    def test_file_written_by_a_real_encoder(self) -> None:
        self.assertEqual(exif.read_exif(samples.HEIC_CAPTURE), FOUND)
        self.assertEqual(exif.read_exif(samples.HEIC), {}, "a HEIC without capture data")

    def test_every_version_of_the_location_box(self) -> None:
        for version in (0, 1, 2):
            self.assertEqual(self.found(samples.heif_file(TIFF, version)), FOUND, version)

    def test_orientation_is_not_taken_from_heif(self) -> None:
        turned = self.file(samples.heif_file(tiff_block(orientation=6)), "a.jpg")
        self.assertFalse(exif.is_turned(turned), "HEIF turns by a box of its own")

    def test_files_without_a_readable_item(self) -> None:
        self.assertEqual(self.found(samples.heif_file(TIFF, item_type=b"mime")), {})
        self.assertEqual(self.found(samples.heif_file(TIFF, method=1)), {}, "item not in the file")
        whole = samples.heif_file(TIFF)
        self.assertEqual(self.found(whole[: whole.index(b"mdat")]), {}, "item beyond the end")
        self.assertEqual(self.found(whole[: whole.index(b"iloc")]), {}, "no places")
        self.assertEqual(self.found(whole[:20]), {})

    def test_every_truncation_and_every_changed_byte_is_survived(self) -> None:
        whole = samples.heif_file(TIFF)
        for cut in range(len(whole)):
            self.assertIn(self.found(whole[:cut]).get("taken", TAKEN[:16]), TAKEN[:16], cut)
        for position in range(len(whole) - len(TIFF)):
            for value in (0, 1, 0x7F, 0xFF):
                changed = whole[:position] + bytes([value]) + whole[position + 1 :]
                self.assertIsInstance(self.found(changed), dict, (position, value))

    def test_claimed_sizes_are_not_read(self) -> None:
        huge = exif_containers.MAX_BLOCK_BYTES + 1
        whole = samples.heif_file(TIFF)
        length_at = whole.index(b"mdat") - 8
        claimed = whole[:length_at] + struct.pack(">I", huge) + whole[length_at + 4 :]
        self.assertEqual(self.found(claimed + bytes(huge)), {}, "an item larger than capture data")
        far = struct.pack(">I4sQ", 1, b"free", 2**64 - 1)
        self.assertEqual(self.found(whole[:20] + far + whole[20:]), {}, "a box beyond any file")
        meta = struct.pack(">I4s", 2**32 - 1, b"meta")
        self.assertIsNone(exif_containers.heif_block(io.BytesIO(whole[:20] + meta + bytes(100))))

    def test_boxes_and_items_are_counted(self) -> None:
        empty = samples.box(b"free", b"")
        whole = samples.heif_file(TIFF)
        many = whole[:20] + empty * exif_containers.MAX_BOXES + whole[20:]
        self.assertIsNone(exif_containers.heif_block(io.BytesIO(many)), "given up after many boxes")
        count = struct.pack(">IHH", 0, 0x4400, 0xFFFF)
        with self.assertRaises(ValueError, msg="items that are not there end the reading"):
            exif_containers._extents(count + bytes(20), 2)

    def test_claimed_extents_are_stepped_over_not_walked(self) -> None:
        # field sizes of 0: an extent takes no bytes, so nothing but the count limits a walk
        entries = b"".join(struct.pack(">HHH", item, 0, 0xFFFF) for item in range(3, 53))
        locations = struct.pack(">IHH", 0, 0, 51) + entries + struct.pack(">HHH", 2, 0, 0xFFFF)
        with mock.patch.object(
            exif_containers._Fields, "number", autospec=True, side_effect=_Fields.number
        ) as number:
            self.assertIsNone(exif_containers._extents(locations, 2), "too many extents")
        self.assertLess(number.call_count, 4 * 52 + 10, "one read per field of an entry")
        beyond = struct.pack(">IHH", 0, 0x4400, 1) + struct.pack(">HHH", 3, 0, 0xFFFF)
        with self.assertRaises(ValueError, msg="extents that are not there end the reading"):
            exif_containers._extents(beyond + bytes(20), 2)


class PngAndWebpTest(FileCase):
    """PNG and WebP carry the same TIFF block in a chunk of their own."""

    def test_png(self) -> None:
        self.assertEqual(exif.read_exif(self.file(samples.png_file(4, 4, TIFF), "a.png")), FOUND)
        whole = samples.png_file(4, 4, TIFF)
        for cut in range(len(whole) - 4):
            self.assertNotIn("lat", exif.read_exif(self.file(whole[:cut], "a.png")), cut)
        ended = samples.png_file(4, 4) + bytes(4) + struct.pack(">I4s", 0, b"IEND") + whole[29:]
        self.assertEqual(exif.read_exif(self.file(ended, "a.png")), {}, "nothing behind the end")

    def test_webp(self) -> None:
        for prefix in (b"", b"Exif\x00\x00"):
            content = samples.webp_with_exif(prefix + TIFF)
            self.assertEqual(exif.read_exif(self.file(content, "a.webp")), FOUND, prefix)
        self.assertEqual(exif.read_exif(self.file(samples.webp_file(4, 4, b"VP8X"), "a.webp")), {})

    def test_claimed_sizes_are_not_read(self) -> None:
        huge = struct.pack(">I4s", exif_containers.MAX_BLOCK_BYTES + 1, b"eXIf")
        png = io.BytesIO(samples.png_file(4, 4) + bytes(4) + huge + TIFF)
        self.assertIsNone(exif_containers.png_block(png))
        chunk = b"EXIF" + struct.pack("<I", exif_containers.MAX_BLOCK_BYTES + 1)
        webp = io.BytesIO(b"RIFF" + bytes(4) + b"WEBP" + chunk + TIFF)
        self.assertIsNone(exif_containers.webp_block(webp))


if __name__ == "__main__":
    unittest.main()
