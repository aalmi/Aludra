"""Reading the pixel size of a JPEG without an image library."""

from __future__ import annotations

import struct

# Start-of-frame markers (0xC0 to 0xCF) carry the size. Three in that range are something else.
FRAMES = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def jpeg_size(data: bytes) -> tuple[int, int]:
    """Return (width, height) from the frame header, or (0, 0) if there is none."""
    position = 2
    while position + 9 <= len(data):
        marker = data[position + 1]
        (length,) = struct.unpack(">H", data[position + 2 : position + 4])
        if marker in FRAMES:
            height, width = struct.unpack(">HH", data[position + 5 : position + 9])
            return width, height
        position += 2 + length
    return 0, 0
