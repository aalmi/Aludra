"""The main colours of a photo: reading the tiny picture, sorting its colours, keeping them."""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

from service.frame_service.photos import palette
from service.frame_service.photos.library import CARD
from service.frame_service.photos.palette import Palette, bmp_pixels, main_colours
from service.tests import photo_samples as samples
from tests.lib import fixtures
from tests.lib.temp import temp_dir

RED, GREEN, BLUE, WHITE, BLACK = (255, 0, 0), (0, 200, 0), (0, 0, 255), (255, 255, 255), (0, 0, 0)
Pixel = tuple[int, int, int]


def bmp(rows: list[list[Pixel]], bits: int = 24, top_down: bool = False) -> bytes:
    """Return an uncompressed BMP file of these rows of (red, green, blue), top row first."""
    width, alpha = len(rows[0]), b"\xff" if bits == 32 else b""
    padding = b"\x00" * (-(width * bits // 8) % 4)
    stored = rows if top_down else rows[::-1]
    pixels = b"".join(
        b"".join(bytes((blue, green, red)) + alpha for red, green, blue in row) + padding
        for row in stored
    )
    height = -len(rows) if top_down else len(rows)
    info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, bits, 0, len(pixels), 0, 0, 0, 0)
    return struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54) + info + pixels


def split(left: Pixel, right: Pixel, left_columns: int, edge: int = 16) -> list[list[Pixel]]:
    """Return a square picture: `left_columns` columns of one colour, the rest of the other."""
    return [[left] * left_columns + [right] * (edge - left_columns) for _ in range(edge)]


def colours_of(rows: list[list[Pixel]]) -> list[str]:
    """Return the main colours of a picture given as rows of pixels."""
    return main_colours([pixel for row in rows for pixel in row])


def channels(colour: str) -> Pixel:
    """Return red, green and blue of a '#rrggbb' text."""
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


class BmpTest(unittest.TestCase):
    """The pixels of the tiny picture, however the converter wrote it."""

    def test_rows_in_both_directions_and_with_and_without_alpha(self) -> None:
        rows = [[RED, GREEN, BLUE], [WHITE, BLACK, RED]]
        flat = [pixel for row in rows for pixel in row]
        self.assertEqual(bmp_pixels(bmp(rows, top_down=True)), flat)
        self.assertEqual(sorted(bmp_pixels(bmp(rows))), sorted(flat))
        self.assertEqual(sorted(bmp_pixels(bmp(rows, bits=32))), sorted(flat))

    def test_anything_else_has_no_pixels(self) -> None:
        good = bmp([[RED, GREEN]])
        compressed = good[:30] + struct.pack("<I", 1) + good[34:]
        paletted = good[:28] + struct.pack("<H", 8) + good[30:]
        for data in (b"", b"BM", samples.jpeg_file(), good[:-3], compressed, paletted):
            self.assertEqual(bmp_pixels(data), [], data[:30])

    def test_a_picture_larger_than_asked_for_has_no_pixels(self) -> None:
        self.assertEqual(len(bmp_pixels(bmp(split(RED, BLUE, 8)))), palette.MAX_PIXELS)
        self.assertEqual(bmp_pixels(bmp(split(RED, BLUE, 8, edge=17))), [])
        self.assertEqual(bmp_pixels(bmp([[RED] * 300])), [], "one long row")


class ColoursTest(unittest.TestCase):
    """Which colours count as the main ones."""

    def test_split_picture_gives_both_colours_the_larger_first(self) -> None:
        self.assertEqual(colours_of(split(RED, BLUE, 10)), ["#ff0000", "#0000ff"])
        self.assertEqual(colours_of(split(RED, BLUE, 6)), ["#0000ff", "#ff0000"])

    def test_picture_of_one_colour_gives_one(self) -> None:
        self.assertEqual(colours_of(split(GREEN, GREEN, 8)), ["#00c800"])
        self.assertEqual(main_colours([]), [])

    def test_near_equal_colours_are_one_colour(self) -> None:
        # Shades of red on both sides of the border between two boxes of colour.
        shades = [(220 + step, 30 - step, 28 + step) for step in (0, 2, 4, 6, 8)]
        rows = [[shades[(row + column) % 5] for column in range(16)] for row in range(16)]
        found = colours_of(rows)
        self.assertEqual(len(found), 1)
        red, green, blue = channels(found[0])
        self.assertTrue(220 <= red <= 228 and 22 <= green <= 30 and 28 <= blue <= 36, found)

    def test_group_of_colours_does_not_wander_away_from_where_it_began(self) -> None:
        # Three shades in a row, 35 apart: the middle one joins the first, the far one is
        # too far from the first and stays a colour of its own.
        shades = [(100, 100, 100)] * 100 + [(135, 100, 100)] * 99 + [(170, 100, 100)] * 57
        self.assertEqual(main_colours(shades), ["#756464", "#aa6464"])

    def test_at_most_four_and_no_speck(self) -> None:
        stripes = [RED, GREEN, BLUE, WHITE, BLACK]
        widths = [5, 4, 3, 3, 1]
        row = [colour for colour, width in zip(stripes, widths) for _ in range(width)]
        self.assertEqual(
            colours_of([row] * 16), ["#ff0000", "#00c800", "#0000ff", "#ffffff"], "the first four"
        )
        speck = split(RED, RED, 8)
        speck[0][:4] = [BLUE] * 4
        self.assertEqual(colours_of(speck), ["#ff0000"], "four pixels are no main colour")

    def test_same_pixels_give_the_same_colours_whatever_their_order(self) -> None:
        rows = split(RED, BLUE, 8)
        pixels = [pixel for row in rows for pixel in row]
        self.assertEqual(main_colours(pixels), main_colours(pixels[::-1]))
        self.assertEqual(main_colours(pixels), ["#0000ff", "#ff0000"], "equal shares: by colour")


class KeepingTest(unittest.TestCase):
    """Colours are computed once per photo and kept in a bounded memory."""

    def setUp(self) -> None:
        self.asked: list[Path] = []
        self.answer: bytes | None = bmp(split(RED, BLUE, 10))
        self.palette = Palette(self.sample)

    def sample(self, file: Path, edge_px: int) -> bytes | None:
        self.assertEqual(edge_px, 16)
        self.asked.append(file)
        return self.answer

    def colours(self, identifier: str) -> list[str]:
        return self.palette.colours(identifier, lambda: Path(identifier))

    def test_computed_once_per_photo(self) -> None:
        self.assertEqual(self.colours("a"), ["#ff0000", "#0000ff"])
        self.assertEqual(self.colours("a"), ["#ff0000", "#0000ff"])
        self.assertEqual(self.asked, [Path("a")])

    def test_unreadable_picture_has_no_colours_and_is_tried_again(self) -> None:
        for answer in (None, b"no picture"):
            self.answer = answer
            self.assertEqual(self.colours("a"), [])
        self.assertEqual(self.palette.colours("b", lambda: None), [], "no file to read")
        self.answer = bmp(split(GREEN, GREEN, 8))
        self.assertEqual(self.colours("a"), ["#00c800"])
        self.assertEqual(len(self.asked), 3)

    def test_memory_is_bounded(self) -> None:
        for number in range(palette.MAX_CACHED + 1):
            self.colours(str(number))
        self.assertEqual(len(self.palette._known), palette.MAX_CACHED)
        self.colours(str(palette.MAX_CACHED))
        self.colours("0")
        self.assertEqual(self.asked.count(Path("0")), 2, "the oldest one went")
        self.assertEqual(self.asked.count(Path(str(palette.MAX_CACHED))), 1)


class ConverterTest(unittest.TestCase):
    """With the converter of this machine (ffmpeg, or sips on macOS) and generated pictures."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        self.store = samples.photo_store(self.root)
        paths = samples.paths_below(self.root)
        self.card, self.scratch = paths.card, paths.temporary
        self.card.mkdir(parents=True)
        self.scratch.mkdir(parents=True, exist_ok=True)

    def photo(self, name: str, rows: list[list[Pixel]]) -> tuple[str, str]:
        bitmap = self.root / "drawn.bmp"
        bitmap.write_bytes(bmp(rows))
        fixtures.convert_image(bitmap, self.card / name)
        return CARD, str(self.card / name)

    def assert_near(self, colour: str, wanted: Pixel) -> None:
        distance = max(abs(one - other) for one, other in zip(channels(colour), wanted))
        self.assertLess(distance, 40, f"{colour} is not {wanted}")

    def test_red_and_blue_picture_gives_red_and_blue(self) -> None:
        found = self.store.colours(self.photo("split.jpg", split(RED, BLUE, 160, edge=256)))
        self.assertEqual(len(found), 2, found)
        self.assert_near(found[0], RED)
        self.assert_near(found[1], BLUE)
        self.assertEqual(list(self.scratch.glob("converter-*")), [])

    def test_photo_of_one_colour_gives_one(self) -> None:
        found = self.store.colours(self.photo("plain.jpg", split(GREEN, GREEN, 8, edge=64)))
        self.assertEqual(len(found), 1, found)
        self.assert_near(found[0], GREEN)

    def test_what_cannot_be_read_has_no_colours(self) -> None:
        broken = self.card / "broken.jpg"
        broken.write_bytes(samples.jpeg_file())
        self.assertEqual(self.store.colours((CARD, str(broken))), [])
        self.assertEqual(self.store.colours((CARD, str(self.card / "missing.jpg"))), [])
        text = self.card / "text.jpg"
        text.write_bytes(b"not a picture at all")
        self.assertIsNone(self.store.converter.sample(text, 16))
