#!/usr/bin/env python3
"""Draws the logo as the picture the device shows from the start.

The same pixels stand on the screen twice: first written straight into the framebuffer, before
the display runs (service/frame_service/system/start_logo.py), then drawn by the display itself
(display/qml/app/StartView.qml), unscaled and on whole pixels. Both read this one file, so the
change from the one to the other moves no pixel.

The geometry is that of logo.svg (README.md): the 96 x 96 grid at 2 pixels per unit, the
whole grid with its clear space, light grey on black. The logo is a stroked line (width 1.4
units, 2.8 pixels, round caps and joins): the distance of each pixel centre to the line gives
the smoothed edge. Python only, so that the file can be made again anywhere:

    python3 branding/start_logo.py display/qml/app

writes start-logo.png and, likewise, start-bar.png: the strips the bar below the logo is put
together from, so that the bar, too, is the same on both. With the same outline it draws the
icon of home screens, the logo on a black tile of 180 x 180 as in logo-tile.svg (the grid at
1.25 pixels per unit, 30 pixels of black around it):

    python3 branding/start_logo.py --tile branding/logo-tile-180.png

tests/build/test_start_logo.py checks that the files in the repository are what this draws.
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from collections.abc import Iterator
from pathlib import Path

Point = tuple[float, float]
Arc = tuple[float, float, int, int]
Corner = tuple[Point, Point, Arc, Point, Point]

GRID = 96
PIXELS_PER_UNIT = 2
SIZE = GRID * PIXELS_PER_UNIT
# The light of the logo on black: #f5f5f7 of logo-boot.svg as a grey, the same in every order of
# the colour channels of a framebuffer.
GREY = 245
STROKE_HALF = 0.7
# The bar below the logo, in pixels: its length and height, and the grey of the empty track
# (#2c2c2e of logo-boot.svg as a grey).
BAR_WIDTH = 240
BAR_HEIGHT = 6
BAR_TRACK = 44
# The tile of logo-tile.svg, in pixels: its side, the black around the grid, pixels per unit.
TILE_SIZE = 180
TILE_MARGIN = 30
TILE_PIXELS_PER_UNIT = 1.25
# The four corners of logo.svg: a straight arm, a quarter circle (centre, and the quarter it
# covers as signs of x and y), and another straight arm.
CORNERS: tuple[Corner, ...] = (
    ((12, 33.2), (12, 26.6), (16, 26.6, -1, -1), (16, 22.6), (22.6, 22.6)),
    ((73.4, 22.6), (80, 22.6), (80, 26.6, 1, -1), (84, 26.6), (84, 33.2)),
    ((84, 62.8), (84, 69.4), (80, 69.4, 1, 1), (80, 73.4), (73.4, 73.4)),
    ((22.6, 73.4), (16, 73.4), (16, 69.4, -1, 1), (12, 69.4), (12, 62.8)),
)
RADIUS = 4
# The star of logo.svg: an eight-pointed compass star as a closed line of 16 points, four long
# tips (radius 19.6), four short ones (16.1) and the points between them (5.4), drawn with the
# same stroke as the frame, so its joins are round.
STAR: tuple[Point, ...] = (
    (48.0, 28.4), (50.1, 43.0), (59.4, 36.6), (53.0, 45.9),
    (67.6, 48.0), (53.0, 50.1), (59.4, 59.4), (50.1, 53.0),
    (48.0, 67.6), (45.9, 53.0), (36.6, 59.4), (43.0, 50.1),
    (28.4, 48.0), (43.0, 45.9), (36.6, 36.6), (45.9, 43.0),
)  # fmt: skip
STAR_CENTRE, STAR_REACH = 48.0, 19.6


def _segment(point: Point, start: Point, end: Point) -> float:
    """Return the distance of `point` to the line from `start` to `end`."""
    (px, py), (ax, ay), (bx, by) = point, start, end
    dx, dy = bx - ax, by - ay
    along = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - along * dx, py - ay - along * dy)


def _quarter(point: Point, arc: Arc) -> float:
    """Return the distance of `point` to a quarter circle, infinite outside its quarter."""
    cx, cy, sx, sy = arc
    x, y = point[0] - cx, point[1] - cy
    if x * sx < 0 or y * sy < 0:
        return math.inf  # the ends of the quarter are those of the straight arms
    return abs(math.hypot(x, y) - RADIUS)


def _corner(point: Point, corner: Corner) -> float:
    first, bend_start, arc, bend_end, last = corner
    return min(
        _segment(point, first, bend_start),
        _quarter(point, arc),
        _segment(point, bend_end, last),
    )


def _star(point: Point) -> float:
    """Return the distance of `point` to the line of the star, infinite far off."""
    px, py = point
    if max(abs(px - STAR_CENTRE), abs(py - STAR_CENTRE)) > STAR_REACH + STROKE_HALF + 1:
        return math.inf
    return min(_segment(point, STAR[index - 1], end) for index, end in enumerate(STAR))


def distance(point: Point) -> float:
    """Return the distance of a point of the grid to the logo's edge, in units (negative on it)."""
    frame = min(_corner(point, corner) for corner in CORNERS)
    return min(frame, _star(point)) - STROKE_HALF


def grey(column: int, row: int) -> int:
    """Return the grey of one pixel: the share of it the logo covers, times its light."""
    centre = ((column + 0.5) / PIXELS_PER_UNIT, (row + 0.5) / PIXELS_PER_UNIT)
    covered = max(0.0, min(1.0, 0.5 - distance(centre) * PIXELS_PER_UNIT))
    return round(GREY * covered)


def rows() -> Iterator[bytes]:
    """Return the rows of the logo, top first, one byte of grey per pixel."""
    for row in range(SIZE):
        yield bytes(grey(column, row) for column in range(SIZE))


def tile_rows() -> Iterator[bytes]:
    """Return the rows of the tile, top first, one byte of grey per pixel."""
    for row in range(TILE_SIZE):
        line = []
        for column in range(TILE_SIZE):
            x = (column + 0.5 - TILE_MARGIN) / TILE_PIXELS_PER_UNIT
            y = (row + 0.5 - TILE_MARGIN) / TILE_PIXELS_PER_UNIT
            covered = max(0.0, min(1.0, 0.5 - distance((x, y)) * TILE_PIXELS_PER_UNIT))
            line.append(round(GREY * covered))
        yield bytes(line)


def _capsule(column: int, row: int, rounded_right: bool = True) -> float:
    """Return how much of a pixel the bar covers: a rectangle with round ends (or a flat right)."""
    x, y = column + 0.5, row + 0.5
    half = BAR_HEIGHT / 2
    right = BAR_WIDTH - half if rounded_right else BAR_WIDTH + half
    nearest = min(max(x, half), right)
    inside = half - math.hypot(x - nearest, y - half)
    if not rounded_right and x > BAR_WIDTH - half:
        inside = min(half - abs(y - half), BAR_WIDTH - x)
    return max(0.0, min(1.0, inside + 0.5))


def bar_rows() -> Iterator[bytes]:
    """Return the three strips of the bar, rows top first.

    Rows 0 to 5: the empty track. Rows 6 to 11: the fill over a track that is round only on
    the left, of which a filled bar takes the columns up to its end and the round end itself.
    Rows 12 to 17: the full bar. StartView.qml and start_logo.py put a bar together alike.
    """
    for strip in ("track", "partial", "full"):
        for row in range(BAR_HEIGHT):
            line = []
            for column in range(BAR_WIDTH):
                fill = _capsule(column, row)
                if strip == "track":
                    line.append(round(BAR_TRACK * fill))
                    continue
                under = BAR_TRACK * _capsule(column, row, rounded_right=strip == "full")
                line.append(round(GREY * fill + under * (1 - fill)))
            yield bytes(line)


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(width: int, lines: Iterator[bytes]) -> bytes:
    """Return a picture as PNG: 8-bit grey, no filter, nothing that changes between runs."""
    picture = list(lines)
    header = struct.pack(">IIBBBBB", width, len(picture), 8, 0, 0, 0, 0)
    raw = b"".join(b"\x00" + line for line in picture)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )


def main(arguments: list[str]) -> int:
    """Write start-logo.png and start-bar.png into the folder named, or the tile. Else return 2."""
    if arguments[:1] == ["--tile"] and len(arguments[1:]) == 1:
        Path(arguments[1]).write_bytes(png(TILE_SIZE, tile_rows()))
        return 0
    if len(arguments) != 1:
        print("usage: python3 branding/start_logo.py <folder> | --tile <file>", file=sys.stderr)
        return 2
    folder = Path(arguments[0])
    (folder / "start-logo.png").write_bytes(png(SIZE, rows()))
    (folder / "start-bar.png").write_bytes(png(BAR_WIDTH, bar_rows()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
