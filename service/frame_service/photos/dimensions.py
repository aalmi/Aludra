"""Width and height of an image file, read from its header without decoding the image."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import BinaryIO, Optional

Size = Optional[tuple[int, int]]
JPEG_FRAME_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
JPEG_STANDALONE = {0x01, *range(0xD0, 0xD8)}
MARKER_BYTES = 2
MARKER_START = 0xFF
HEAD_BYTES = 32
MAX_SEGMENTS = 500


def _jpeg(file: BinaryIO) -> Size:
    file.seek(2)
    for _ in range(MAX_SEGMENTS):
        marker = file.read(MARKER_BYTES)
        if len(marker) < MARKER_BYTES or marker[0] != MARKER_START:
            return None
        if marker[1] in JPEG_STANDALONE or marker[1] == MARKER_START:
            file.seek(-1 if marker[1] == MARKER_START else 0, 1)
            continue
        length = struct.unpack(">H", file.read(2))[0]
        if marker[1] in JPEG_FRAME_MARKERS:
            height, width = struct.unpack(">xHH", file.read(5))
            return width, height
        file.seek(length - 2, 1)
    return None


def _webp(head: bytes) -> Size:
    chunk = head[12:16]
    if chunk == b"VP8X":
        width = int.from_bytes(head[24:27], "little") + 1
        height = int.from_bytes(head[27:30], "little") + 1
        return width, height
    if chunk == b"VP8 ":
        width, height = struct.unpack("<HH", head[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if chunk == b"VP8L":
        bits = int.from_bytes(head[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def _from_head(head: bytes, file: BinaryIO) -> Size:
    if head[:3] == b"\xff\xd8\xff":
        return _jpeg(file)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", head[16:24])
        return width, height
    if head[:6] in (b"GIF87a", b"GIF89a"):
        width, height = struct.unpack("<HH", head[6:10])
        return width, height
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return _webp(head)
    return None


def image_size(path: Path) -> Size:
    """Return (width, height) of a JPEG, PNG, GIF or WebP file, None for anything else."""
    try:
        with path.open("rb") as file:
            return _from_head(file.read(HEAD_BYTES), file)
    except (OSError, struct.error):
        return None  # unreadable or cut off: the size stays unknown
