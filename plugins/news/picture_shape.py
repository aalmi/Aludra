"""Reads the shape of a stored picture (width / height) from its first bytes: JPEG, PNG, WebP.

The display decodes a picture no larger than its box only when it knows the shape beforehand
(RoundedImage `aspectHint`). Without it, it has to decode a square with room to spare.
"""

from __future__ import annotations

from pathlib import Path

# Enough for the headers of every format here, an EXIF block of 64 KB before the frame included.
HEAD_BYTES = 256 * 1024
# The markers of a JPEG frame header that carry the size (SOF0 to SOF15 without DHT, JPG, DAC).
JPEG_FRAMES = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
# Markers without a length: start of image, TEM and the restart markers.
JPEG_BARE = frozenset({0xD8, 0x01, *range(0xD0, 0xD8)})
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_MARK = 0xFF
# Bytes of a WebP up to the end of the size in each of its three kinds of header.
WEBP_HEAD = 30


def aspect_of(path: Path) -> float | None:
    """Return width / height of the picture in a file, or None if it cannot be told."""
    try:
        with path.open("rb") as file:
            head = file.read(HEAD_BYTES)
    except OSError:
        return None
    size = size_of(head)
    if size is None or size[0] <= 0 or size[1] <= 0:
        return None
    return round(size[0] / size[1], 4)


def size_of(head: bytes) -> tuple[int, int] | None:
    """Return width and height from the first bytes of a picture, None if they cannot be told."""
    if head.startswith(b"\xff\xd8"):
        return _jpeg_size(head)
    if head.startswith(PNG_SIGNATURE) and head[12:16] == b"IHDR":
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return _webp_size(head)
    return None


def _jpeg_size(head: bytes) -> tuple[int, int] | None:
    """Width and height from the frame header of a JPEG."""
    at = 2
    while at + 9 <= len(head):
        if head[at] != JPEG_MARK:
            return None
        marker = head[at + 1]
        if marker == JPEG_MARK:  # fill byte
            at += 1
        elif marker in JPEG_BARE:
            at += 2
        elif marker in JPEG_FRAMES:
            height = int.from_bytes(head[at + 5 : at + 7], "big")
            return int.from_bytes(head[at + 7 : at + 9], "big"), height
        else:
            at += 2 + int.from_bytes(head[at + 2 : at + 4], "big")
    return None


def _webp_size(head: bytes) -> tuple[int, int] | None:
    """Width and height of a lossy, lossless or extended WebP."""
    chunk = head[12:16]
    if len(head) < WEBP_HEAD:
        return None
    if chunk == b"VP8 ":
        width = int.from_bytes(head[26:28], "little") & 0x3FFF
        return width, int.from_bytes(head[28:30], "little") & 0x3FFF
    if chunk == b"VP8L":
        bits = int.from_bytes(head[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X":
        width = int.from_bytes(head[24:27], "little") + 1
        return width, int.from_bytes(head[27:30], "little") + 1
    return None
