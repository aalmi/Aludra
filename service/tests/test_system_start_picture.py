"""The picture of the start as screen pixels (start_picture.py)."""

from __future__ import annotations

import struct
import unittest
import zlib

from service.frame_service.system import start_logo
from service.frame_service.system import start_picture as picture
from service.frame_service.system.start_picture import Framebuffer, Glyph
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

# Three columns and two rows that can all be told apart, on a screen of 7 x 5 pixels.
SMALL = Glyph(3, 2, bytes((1, 2, 3, 4, 5, 6)))


def content_picture(glyph: Glyph, width: int, height: int) -> list[list[int]]:
    """Return the picture the display shows before it is turned: the glyph centred, rounded down."""
    shown = [[0] * width for _ in range(height)]
    left, top = (width - glyph.width) // 2, (height - glyph.height) // 2
    for row in range(glyph.height):
        for column in range(glyph.width):
            shown[top + row][left + column] = glyph.pixels[row * glyph.width + column]
    return shown


def turned_anticlockwise(shown: list[list[int]], turn: int) -> list[list[int]]:
    """Return the picture turned anticlockwise by `turn` degrees, a quarter at a time."""
    for _ in range(turn // 90):
        # A quarter anticlockwise: the last column becomes the first row.
        shown = [list(column) for column in zip(*shown)][::-1]
    return shown


def on_screen(glyph: Glyph, width: int, height: int, turn: int) -> list[list[int]]:
    """Return the grey of every pixel of the screen with the glyph centred in the picture."""
    screen = Framebuffer(width, height, 32, width * 4, 0)
    content_width, content_height = picture.content_size(width, height, turn)
    at = ((content_width - glyph.width) // 2, (content_height - glyph.height) // 2)
    data = picture.frame(screen, [picture.placed(glyph, width, height, turn, at)])
    return [[data[(row * width + column) * 4] for column in range(width)] for row in range(height)]


def strips_file() -> Glyph:
    """Return the three strips of the bar as the display has them."""
    return picture.read_png(start_logo.STRIPS)


class PlacementTest(unittest.TestCase):
    """Logo and bar lie where the turned picture of the display puts them."""

    def test_every_turn_matches_the_turned_picture(self) -> None:
        for turn in start_logo.ROTATIONS:
            with self.subTest(turn=turn):
                sideways = turn in (90, 270)
                content = content_picture(SMALL, 5 if sideways else 7, 7 if sideways else 5)
                self.assertEqual(on_screen(SMALL, 7, 5, turn), turned_anticlockwise(content, turn))

    def test_on_the_tablet(self) -> None:
        # 800 x 1280 built in, turned by 270: the picture is 1280 x 800, its top at the right
        # edge of the screen. The logo of 192 pixels lies at (544, 304) of the picture, its top
        # left pixel is pixel (495, 544) of the screen. The bar of 240 x 6 at (520, 568), so it
        # takes the columns 226 to 231 of the screen and the rows 520 to 759 (tst_start.qml).
        logo = picture.read_png(start_logo.LOGO)
        screen = Framebuffer(800, 1280, 32, 3200, 0)
        shown, bar_at = picture.layout(screen, logo, strips_file(), 270)
        self.assertEqual(
            (shown.left, shown.top, len(shown.rows), len(shown.rows[0])), (304, 544, 192, 192)
        )
        self.assertEqual(shown.rows[0][-1], logo.pixels[0])
        self.assertEqual(bar_at, (520, 568))
        empty = picture.bar(strips_file(), 0)
        on = picture.placed(empty, 800, 1280, 270, bar_at)
        self.assertEqual((on.left, on.top, len(on.rows), len(on.rows[0])), (226, 520, 240, 6))

    def test_a_picture_larger_than_the_screen_is_not_drawn(self) -> None:
        with self.assertRaises(picture.UnsupportedError):
            picture.placed(SMALL, 2, 9, 0, (0, 0))


class BarTest(unittest.TestCase):
    """The bar is put together from the three strips as StartView.qml does it."""

    def test_width(self) -> None:
        strips = strips_file()
        self.assertEqual((strips.width, strips.height), (240, 18))
        widths = [picture.bar_width(value, strips) for value in (0, 0.001, 0.5, 0.9, 1, 2)]
        self.assertEqual(widths, [0, 6, 120, 216, 240, 240])

    def test_pieces(self) -> None:
        strips = strips_file()
        self.assertEqual(picture.bar(strips, 0).pixels, strips.pixels[: 240 * 6])
        self.assertEqual(picture.bar(strips, 1).pixels, strips.pixels[240 * 12 :])
        half = picture.bar(strips, 0.5)
        for row in range(6):
            line, part, track = half.row(row), strips.row(6 + row), strips.row(row)
            self.assertEqual(line[:117], part[:117], "the fill up to its round end")
            self.assertEqual(line[117:120], part[237:], "the round end")
            self.assertEqual(line[120:], track[120:], "the empty rest")

    def test_strips(self) -> None:
        strips = strips_file()
        middle = strips.row(3)
        self.assertEqual(middle[120], 44, "the track, grey 44")
        self.assertEqual(strips.row(9)[120], 245, "the fill, as light as the logo")


class PixelFormatTest(unittest.TestCase):
    """16, 24 and 32 bits per pixel, any order of the colour channels."""

    def test_formats(self) -> None:
        row = bytes((0, 128, 245, 255))
        four = bytes(value for g in row for value in [g] * 4)
        self.assertEqual(picture.encoded(row, 32), four)
        self.assertEqual(picture.encoded(row, 24), bytes(value for g in row for value in [g] * 3))
        expected = b"".join(struct.pack("<H", (g >> 3) << 11 | (g >> 2) << 5 | g >> 3) for g in row)
        self.assertEqual(picture.encoded(row, 16), expected)

    def test_line_length(self) -> None:
        glyph = Glyph(3, 2, bytes((40, 80, 120, 160, 200, 240)))
        screen = Framebuffer(7, 5, 16, 20, 0)  # 6 bytes left over at the end of every line
        data = picture.frame(screen, [picture.placed(glyph, 7, 5, 0, (2, 1))])
        self.assertEqual(len(data), 100)
        self.assertEqual(data[20 + 4 : 20 + 10], picture.encoded(bytes((40, 80, 120)), 16))
        self.assertEqual(data[40 + 4 : 40 + 10], picture.encoded(bytes((160, 200, 240)), 16))
        self.assertEqual(data[20 + 10 : 40 + 4], bytes(14))


def png(width: int, rows: list[bytes], filters: list[int]) -> bytes:
    """Return a PNG of 8-bit grey whose lines are stored with the PNG filters given."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    raw, previous = b"", bytes(width)
    for row, kind in zip(rows, filters):
        stored = bytearray()
        for index, value in enumerate(row):
            left = row[index - 1] if index else 0
            up, corner = previous[index], previous[index - 1] if index else 0
            guess = left + up - corner
            options = (
                (abs(guess - left), left),
                (abs(guess - up), up),
                (abs(guess - corner), corner),
            )
            base = (0, left, up, (left + up) // 2, min(options)[1])[kind]
            stored.append((value - base) & 0xFF)
        raw += bytes((kind,)) + bytes(stored)
        previous = row
    header = struct.pack(">IIBBBBB", width, len(rows), 8, 0, 0, 0, 0)
    body = chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + body


class PngTest(unittest.TestCase):
    """The PNG is read as the display reads it."""

    def test_all_five_filters(self) -> None:
        rows = [bytes((17 * r + 31 * c * c) % 256 for c in range(9)) for r in range(5)]
        path = temp_dir(self) / "logo.png"
        path.write_bytes(png(9, rows, [0, 1, 2, 3, 4]))
        self.assertEqual(picture.read_png(path), Glyph(9, 5, b"".join(rows)))

    def test_colour_is_refused(self) -> None:
        path = temp_dir(self) / "logo.png"
        coloured = png(2, [bytes(2)], [0]).replace(
            bytes((8, 0, 0, 0, 0)), bytes((8, 2, 0, 0, 0)), 1
        )
        path.write_bytes(coloured)
        with self.assertRaises(picture.UnsupportedError):
            picture.read_png(path)

    def test_the_files_of_the_display(self) -> None:
        logo = picture.read_png(start_logo.LOGO)
        self.assertEqual((logo.width, logo.height), (192, 192))
        self.assertEqual((min(logo.pixels), max(logo.pixels)), (0, 245))
        self.assertEqual(start_logo.LOGO, REPO / "display/qml/app/start-logo.png")
        self.assertEqual(start_logo.STRIPS, REPO / "display/qml/app/start-bar.png")
        # On the device the service and the display lie side by side as in the repository
        # (build/program.sh, build/display.sh), and the build of the display takes every file.
        build = (REPO / "display/tools/build.sh").read_text(encoding="utf-8")
        self.assertIn("find qml -type f ! -name '*.frag'", build)


class SameAsTheDisplayTest(unittest.TestCase):
    """The numbers the display's start view puts the picture together with are the same here."""

    def test_style(self) -> None:
        style = (REPO / "display/qml/Frame/Style.qml").read_text(encoding="utf-8")
        strips = strips_file()
        expected = {
            "startBarGapPx": str(picture.BAR_GAP),
            "startBarWidthPx": str(strips.width),
            "startBarHeightPx": str(strips.height // 3),
            "startBarCap": str(start_logo.BAR_CAP),
            "startExpectedMs": str(round(start_logo.EXPECTED_S * 1000)),
        }
        for name, value in expected.items():
            self.assertIn(f" {name}: {value}\n", style, name)
