"""The shape of a stored picture, read from its first bytes, and handed to the display."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from plugins.news import picture_shape
from plugins.news.tests import support

APP0 = b"\xff\xe0\x00\x10JFIF\x00" + bytes(9)
EXIF = b"\xff\xe1" + (2 + 3000).to_bytes(2, "big") + bytes(3000)


def jpeg(width: int, height: int, before: bytes = APP0) -> bytes:
    """A JPEG head: start, other segments, a baseline frame header of the given size."""
    frame = b"\xff\xc0\x00\x11\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big")
    return b"\xff\xd8" + before + frame + bytes(12) + b"\xff\xd9"


def png(width: int, height: int) -> bytes:
    """A PNG head with its IHDR chunk."""
    size = width.to_bytes(4, "big") + height.to_bytes(4, "big")
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR" + size + bytes(9)


def webp(kind: bytes, size: bytes) -> bytes:
    """A WebP head: the RIFF frame, the kind of chunk and the bytes after its length."""
    return b"RIFF\x00\x00\x00\x00WEBP" + kind + b"\x00\x00\x00\x00" + size + bytes(8)


class ShapeTest(unittest.TestCase):
    """Width / height of the formats the plugin stores."""

    def shape(self, data: bytes) -> float | None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "picture"
            path.write_bytes(data)
            return picture_shape.aspect_of(path)

    def test_jpeg(self) -> None:
        self.assertEqual(self.shape(jpeg(640, 360)), 1.7778)
        self.assertEqual(self.shape(jpeg(600, 800, APP0 + EXIF)), 0.75)
        progressive = jpeg(1280, 720).replace(b"\xff\xc0", b"\xff\xc2")
        self.assertEqual(self.shape(progressive), 1.7778)

    def test_png(self) -> None:
        self.assertEqual(self.shape(png(1280, 853)), 1.5006)

    def test_webp_lossy_lossless_and_extended(self) -> None:
        lossy = bytes(6) + (640).to_bytes(2, "little") + (480).to_bytes(2, "little")
        self.assertEqual(self.shape(webp(b"VP8 ", lossy)), 1.3333)
        bits = (400 - 1) | ((300 - 1) << 14)
        self.assertEqual(self.shape(webp(b"VP8L", b"\x2f" + bits.to_bytes(4, "little"))), 1.3333)
        extended = bytes(4) + (1279).to_bytes(3, "little") + (719).to_bytes(3, "little")
        self.assertEqual(self.shape(webp(b"VP8X", extended)), 1.7778)

    def test_what_tells_no_size_gives_none(self) -> None:
        for data in (support.SIZELESS_JPEG, b"", b"<html></html>", png(0, 10), jpeg(640, 360)[:20]):
            with self.subTest(data=data[:12]):
                self.assertIsNone(self.shape(data))
        self.assertIsNone(picture_shape.aspect_of(Path("/nonexistent/picture.jpg")))


class ItemsTest(support.NewsCase):
    """Every item carries the shape of its stored picture."""

    def test_items_carry_the_shape_of_their_picture(self) -> None:
        self.net.pictures = jpeg(640, 360)
        every = [item for items in self.data()["categories"].values() for item in items]
        items = [item for item in every if not item["text_only"]]
        self.assertTrue(items)
        self.assertEqual({item["image_aspect"] for item in items}, {1.7778})
        self.assertEqual({item["image_aspect"] for item in every if item["text_only"]}, {None})
        self.assertIn(1.7778, {item["image_large_aspect"] for item in items})

    def test_without_a_stored_picture_there_is_no_shape(self) -> None:
        self.net.pictures = support.SIZELESS_JPEG  # not stored: its size is unknown
        items = [item for items in self.data()["categories"].values() for item in items]
        self.assertEqual({item["image_aspect"] for item in items}, {None})
        self.assertEqual({item["image_large_aspect"] for item in items}, {None})
