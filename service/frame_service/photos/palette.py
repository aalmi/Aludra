"""The main colours of a photo, for plugins that follow the photo that is showing.

The converter squeezes the picture into a tiny uncompressed one (16 x 16 pixels as BMP).
Its pixels are sorted into coarse boxes of colour, neighbouring boxes are joined, and the
largest groups are the main colours. Only the standard library is needed for that.
"""

from __future__ import annotations

import math
import struct
import threading
from pathlib import Path
from typing import Callable

SAMPLE_EDGE_PX = 16
MAX_PIXELS = SAMPLE_EDGE_PX * SAMPLE_EDGE_PX
MAX_COLOURS = 4
# Each channel is cut into 8 steps: 512 boxes of colour.
BOX_SHIFT = 5
# A box of colour closer than this (of 255 per channel) to the box a group began with joins it.
SAME_COLOUR = 56
# A colour on less than this share of the picture is no main colour.
MIN_SHARE = 0.08
MAX_CACHED = 500
FILE_HEADER_BYTES, INFO_HEADER_BYTES = 14, 40
BITS_BGR, BITS_BGRA = 24, 32
Pixel = tuple[int, int, int]
# Number of pixels and the sums of their red, green and blue.
Group = list[int]


def bmp_pixels(data: bytes) -> list[Pixel]:
    """Return the pixels (red, green, blue) of an uncompressed BMP file, [] if it is none."""
    if data[:2] != b"BM" or len(data) < FILE_HEADER_BYTES + INFO_HEADER_BYTES:
        return []
    start = struct.unpack_from("<I", data, 10)[0]
    width, height, _, bits, compression = struct.unpack_from("<iiHHI", data, 18)
    plain = compression == 0 or (compression == 3 and bits == BITS_BGRA)  # noqa: PLR2004 - bit fields
    if bits not in (BITS_BGR, BITS_BGRA) or not plain or width <= 0 or height == 0:
        return []
    if width * abs(height) > MAX_PIXELS:
        return []  # not the tiny picture that was asked for: a list of millions of pixels
    step = bits // 8
    row_bytes = (width * step + 3) // 4 * 4
    if start + row_bytes * abs(height) > len(data):
        return []
    rows = range(start, start + abs(height) * row_bytes, row_bytes)
    return [
        (data[position + 2], data[position + 1], data[position])
        for row in rows
        for position in range(row, row + width * step, step)
    ]


def _distance(first: Group, second: Group) -> float:
    return math.dist(
        [value / first[0] for value in first[1:]], [value / second[0] for value in second[1:]]
    )


def _hex(group: Group) -> str:
    red, green, blue = (round(value / group[0]) for value in group[1:])
    return f"#{red:02x}{green:02x}{blue:02x}"


def main_colours(pixels: list[Pixel]) -> list[str]:
    """Return up to four main colours as '#rrggbb', the most frequent first.

    The same pixels always give the same colours: boxes are taken by size, equal ones in
    the order of their colour.
    """
    boxes: dict[Pixel, Group] = {}
    for red, green, blue in pixels:
        box = boxes.setdefault((red >> BOX_SHIFT, green >> BOX_SHIFT, blue >> BOX_SHIFT), [0] * 4)
        box[0] += 1
        box[1] += red
        box[2] += green
        box[3] += blue
    # A group grows around the box it began with. Measured against that box, not against
    # the mean of the group: the mean wanders, and a wandering group ends up as grey mud.
    began: list[Group] = []
    groups: list[Group] = []
    for _, box in sorted(boxes.items(), key=lambda item: (-item[1][0], item[0])):
        near = next(
            (index for index, first in enumerate(began) if _distance(first, box) < SAME_COLOUR),
            len(groups),
        )
        if near == len(groups):
            began.append(box)
            groups.append([0] * 4)
        groups[near] = [mine + other for mine, other in zip(groups[near], box)]
    groups.sort(key=lambda group: -group[0])  # stable: equal groups keep their order
    least = MIN_SHARE * len(pixels)
    main = [group for index, group in enumerate(groups) if index == 0 or group[0] >= least]
    return [_hex(group) for group in main[:MAX_COLOURS]]


class Palette:
    """Computes the main colours once per photo and keeps them in memory."""

    def __init__(self, sample: Callable[[Path, int], bytes | None]) -> None:
        """Create it. `sample(file, edge)` returns the picture as a tiny BMP file, or None."""
        self._sample = sample
        self._lock = threading.Lock()
        self._known: dict[str, list[str]] = {}

    def colours(self, identifier: str, file: Callable[[], Path | None]) -> list[str]:
        """Return the main colours of the photo with this id. `file()` names its picture.

        A picture that cannot be read has none (an empty list), and is tried again the next
        time: the card may have been busy.
        """
        with self._lock:
            known = self._known.get(identifier)
        if known is not None:
            return list(known)
        path = file()
        data = self._sample(path, SAMPLE_EDGE_PX) if path else None
        found = main_colours(bmp_pixels(data)) if data else []
        if found:
            with self._lock:
                if len(self._known) >= MAX_CACHED:
                    del self._known[next(iter(self._known))]  # the oldest goes
                self._known[identifier] = found
        return found
