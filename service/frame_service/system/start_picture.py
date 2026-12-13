"""The picture of the start as screen pixels: logo, bar, turned and placed.

What start_logo.py writes into the framebuffer, built the way StartView.qml draws it: both take
the pixels of `start-logo.png` and `start-bar.png` (branding/start_logo.py) unscaled, centre the
logo in the turned picture on whole pixels (rounding down), put the bar BAR_GAP pixels below it
and fill it by the same rule (`bar_width`, `bar`). Stdlib only: it runs at boot, with `-S`.
"""

from __future__ import annotations

import math
import zlib
from pathlib import Path
from typing import NamedTuple

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
GREY_HEADER = bytes((8, 0, 0, 0, 0))  # 8 bits, grey, deflate, standard filters, no interlacing
BITS = (16, 24, 32)
# 16 bits: RGB 565, little-endian. Red and blue take the same five bits, so BGR 565 is the same.
LOW_565 = bytes(((grey >> 2) << 5 | grey >> 3) & 0xFF for grey in range(256))
HIGH_565 = bytes((grey >> 3) << 3 | grey >> 5 for grey in range(256))
NONE, SUB, UP, AVERAGE, PAETH = 0, 1, 2, 3, 4
TURN_LEFT, TURN_HALF, TURN_RIGHT = 90, 180, 270  # anticlockwise, as the setting counts
# Pixels between the logo (its whole square) and the bar, as Style.startBarGapPx.
BAR_GAP = 72


class Glyph(NamedTuple):
    """A picture of one byte of grey per pixel, rows top first."""

    width: int
    height: int
    pixels: bytes

    def row(self, index: int) -> bytes:
        """Return one row."""
        return self.pixels[index * self.width : (index + 1) * self.width]


class Framebuffer(NamedTuple):
    """What sysfs says about a framebuffer. `pan` is the byte where the visible part begins."""

    width: int
    height: int
    bits: int
    stride: int
    pan: int


class Placed(NamedTuple):
    """A glyph on the screen: its left and top pixel there and its rows, turned."""

    left: int
    top: int
    rows: list[bytes]


class UnsupportedError(ValueError):
    """The framebuffer or the picture is of a kind this does not write."""


def _predicted(kind: int, left: int, up: int, corner: int) -> int:
    """Return what a PNG filter predicts for a byte from its neighbours."""
    if kind == SUB:
        return left
    if kind == UP:
        return up
    if kind == AVERAGE:
        return (left + up) // 2
    if kind == PAETH:
        guess = left + up - corner
        nearest = min(
            (abs(guess - left), left), (abs(guess - up), up), (abs(guess - corner), corner)
        )
        return nearest[1]
    return 0


def _unfilter(kind: int, line: bytearray, previous: bytes) -> None:
    """Undo the PNG filter of one line of one byte per pixel, in place."""
    if kind == NONE:
        return
    for index, stored in enumerate(line):
        left, corner = (line[index - 1], previous[index - 1]) if index else (0, 0)
        line[index] = (stored + _predicted(kind, left, previous[index], corner)) & 0xFF


def _chunks(data: bytes) -> tuple[bytes, bytes]:
    """Return the header and the joined picture data of a PNG."""
    position, header, compressed = len(PNG_SIGNATURE), b"", b""
    while position + 8 <= len(data):
        length = int.from_bytes(data[position : position + 4], "big")
        kind, body = data[position + 4 : position + 8], data[position + 8 : position + 8 + length]
        header = body if kind == b"IHDR" else header
        compressed += body if kind == b"IDAT" else b""
        position += 12 + length
    return header, compressed


def read_png(path: Path) -> Glyph:
    """Read a PNG of 8-bit grey without interlacing (what branding/start_logo.py writes)."""
    data = path.read_bytes()
    header, compressed = _chunks(data) if data.startswith(PNG_SIGNATURE) else (b"", b"")
    if header[8:] != GREY_HEADER:
        raise UnsupportedError(f"{path} is no PNG of 8-bit grey without interlacing")
    width, height = int.from_bytes(header[0:4], "big"), int.from_bytes(header[4:8], "big")
    raw, previous, pixels = zlib.decompress(compressed), bytes(width), bytearray()
    for row in range(height):
        start = row * (width + 1)
        if raw[start] > PAETH:
            raise UnsupportedError(f"{path}: unknown filter {raw[start]}")
        line = bytearray(raw[start + 1 : start + 1 + width])
        _unfilter(raw[start], line, previous)
        pixels += line
        previous = bytes(line)
    return Glyph(width, height, bytes(pixels))


def bar_width(progress: float, strips: Glyph) -> int:
    """Return how many pixels of the bar are filled. Never less than its round end."""
    height = strips.height // 3
    if progress <= 0:
        return 0
    return min(strips.width, max(height, math.floor(progress * strips.width)))


def bar(strips: Glyph, progress: float) -> Glyph:
    """Return the bar filled to `progress`, from the three strips of start-bar.png.

    The filled part takes the columns of the middle strip up to its end and that strip's round
    end. The rest is the empty track. Full, it is the third strip.
    """
    width, height = strips.width, strips.height // 3
    filled, cap = bar_width(progress, strips), height // 2
    rows = []
    for index in range(height):
        track, part = strips.row(index), strips.row(height + index)
        if filled == 0:
            rows.append(track)
        elif filled == width:
            rows.append(strips.row(2 * height + index))
        else:
            rows.append(part[: filled - cap] + part[width - cap :] + track[filled:])
    return Glyph(width, height, b"".join(rows))


def content_size(width: int, height: int, turned: int) -> tuple[int, int]:
    """Return the size of the picture the display shows on a screen of `width` x `height`."""
    return (height, width) if turned in (TURN_LEFT, TURN_RIGHT) else (width, height)


def placed(glyph: Glyph, width: int, height: int, turned: int, at: tuple[int, int]) -> Placed:
    """Place a glyph whose top left pixel lies at `at` in the turned picture onto the screen."""
    u, v = at
    w, h, pixels = glyph.width, glyph.height, glyph.pixels
    content_width, content_height = content_size(width, height, turned)
    if u < 0 or v < 0 or u + w > content_width or v + h > content_height:
        raise UnsupportedError(f"the picture does not fit on {width}x{height}")
    rows = [glyph.row(r) for r in range(h)]
    if turned == TURN_LEFT:  # the top of the picture at the left edge of the screen
        return Placed(v, height - u - w, [pixels[c::w] for c in reversed(range(w))])
    if turned == TURN_HALF:
        return Placed(width - u - w, height - v - h, [row[::-1] for row in reversed(rows)])
    if turned == TURN_RIGHT:  # the top of the picture at the right edge
        return Placed(width - v - h, u, [pixels[c::w][::-1] for c in range(w)])
    return Placed(u, v, rows)


def layout(
    screen: Framebuffer, logo: Glyph, strips: Glyph, turned: int
) -> tuple[Placed, tuple[int, int]]:
    """Return the logo on the screen and where the bar begins in the turned picture.

    As StartView.qml: the logo centred, rounded down. The bar centred below it.
    """
    content_width, content_height = content_size(screen.width, screen.height, turned)
    left, top = (content_width - logo.width) // 2, (content_height - logo.height) // 2
    bar_at = ((content_width - strips.width) // 2, top + logo.height + BAR_GAP)
    return placed(logo, screen.width, screen.height, turned, (left, top)), bar_at


def encoded(row: bytes, bits: int) -> bytes:
    """Return a row of grey as pixels of `bits` bits."""
    parts = (
        (row.translate(LOW_565), row.translate(HIGH_565))
        if bits == BITS[0]
        else (row,) * (bits // 8)
    )
    result = bytearray(len(row) * len(parts))
    for index, part in enumerate(parts):
        result[index :: len(parts)] = part
    return bytes(result)


def blit(target: bytearray, screen: Framebuffer, glyph: Placed) -> None:
    """Write a placed glyph into a picture of the whole visible framebuffer."""
    offset = glyph.left * screen.bits // 8
    for index, row in enumerate(glyph.rows):
        start = (glyph.top + index) * screen.stride + offset
        pixels = encoded(row, screen.bits)
        target[start : start + len(pixels)] = pixels


def frame(screen: Framebuffer, glyphs: list[Placed]) -> bytes:
    """Return the whole visible framebuffer: black, with the glyphs."""
    result = bytearray(screen.stride * screen.height)
    for glyph in glyphs:
        blit(result, screen, glyph)
    return bytes(result)
