"""Where the EXIF data lies in picture files that are no JPEG: HEIF (HEIC, AVIF), PNG, WebP.

Each function gets an open file and returns the TIFF block of its EXIF data, or None. The
files come from a card or a phone and may be damaged or crafted: every count and length is
limited before it is used, and nothing is read that a field of the file merely claims.
A truncated field ends in `struct.error` or `ValueError`, which the caller takes as "none".
"""

from __future__ import annotations

import struct
from collections.abc import Iterator
from typing import BinaryIO

# Capture data are a few kB. An iPhone adds maker notes of some kB more. A block that claims
# more than this is not read at all.
MAX_BLOCK_BYTES = 1024 * 1024
# The `meta` box of a photo in tiles lists every tile: a few kB, rarely some 10 kB.
MAX_META_BYTES = 4 * 1024 * 1024
MAX_BOXES = 500
MAX_ITEMS = 5000
MAX_EXTENTS = 16
BOX_HEAD, BOX_HEAD_LARGE, LARGE_SIZE = 8, 16, 1
EXIF_ITEM = b"Exif"
EXIF_PREFIX = b"Exif\x00\x00"
INFE_WITH_TYPE = 2  # from this version on an item entry names its type
ILOC_WITH_METHOD = (1, 2)
ILOC_WIDE_COUNTS = 2
FROM_FILE = 0
FIELD_SIZES = (0, 4, 8)
PNG_START = b"\x89PNG\r\n\x1a\n"
PNG_CHUNK_HEAD, PNG_CHECKSUM = 8, 4
RIFF_HEAD, RIFF_CHUNK_HEAD = 12, 8
Extent = tuple[int, int]  # offset in the file, length


class _Fields:
    """Reads big-endian numbers one after the other from a block. Too short is a ValueError."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.position = 0

    def number(self, size: int) -> int:
        end = self.position + size
        if end > len(self.data):
            raise ValueError("field beyond the end of its box")
        value = int.from_bytes(self.data[self.position : end], "big")
        self.position = end
        return value

    def skip(self, size: int) -> None:
        """Step over `size` bytes without reading them, however many a count claims."""
        if self.position + size > len(self.data):
            raise ValueError("field beyond the end of its box")
        self.position += size


def _boxes(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    """Yield type and content of the boxes lying one after the other in `data`."""
    position = 0
    for _ in range(MAX_BOXES):
        if position + BOX_HEAD > len(data):
            return
        size, kind = struct.unpack(">I4s", data[position : position + BOX_HEAD])
        head = BOX_HEAD
        if size == LARGE_SIZE:
            size, head = struct.unpack(">Q", data[position + 8 : position + 16])[0], BOX_HEAD_LARGE
        size = size or len(data) - position  # 0: up to the end
        if size < head or position + size > len(data):
            return
        yield kind, data[position + head : position + size]
        position += size


def _meta_box(file: BinaryIO) -> bytes | None:
    """Return the content of the `meta` box at the top level of a HEIF file, or None."""
    for _ in range(MAX_BOXES):
        start = file.read(BOX_HEAD)
        if len(start) < BOX_HEAD:
            return None
        size, kind = struct.unpack(">I4s", start)
        head = BOX_HEAD
        if size == LARGE_SIZE:
            size, head = struct.unpack(">Q", file.read(8))[0], BOX_HEAD_LARGE
        if kind == b"meta":
            wanted = MAX_META_BYTES if size == 0 else size - head
            return file.read(wanted) if 0 < wanted <= MAX_META_BYTES else None
        if size < head:
            return None  # 0 (the last box) or nonsense: nothing follows
        file.seek(size - head, 1)
    return None


def _exif_item(item_infos: bytes) -> int | None:
    """Return the number of the item of type `Exif` from the content of an `iinf` box."""
    entries_start = 8 if item_infos[0] > 0 else 6  # version, flags, count (wider from 1 on)
    for kind, entry in _boxes(item_infos[entries_start:]):
        if kind != b"infe" or entry[0] < INFE_WITH_TYPE:
            continue
        fields = _Fields(entry)
        fields.skip(4)
        item = fields.number(2 if entry[0] == INFE_WITH_TYPE else 4)
        fields.skip(2)
        if entry[fields.position : fields.position + 4] == EXIF_ITEM:
            return item
    return None


def _extents(locations: bytes, wanted: int) -> list[Extent] | None:
    """Return where the item `wanted` lies in the file, from the content of an `iloc` box.

    None if the item is not listed, lies somewhere else than in the file itself (in the
    `idat` box, in another item) or the box uses field sizes the format does not know.
    """
    fields = _Fields(locations)
    version = fields.number(1)
    fields.skip(3)
    sizes = fields.number(2)
    offset_size, length_size, base_size, index_size = (sizes >> n & 15 for n in (12, 8, 4, 0))
    if {offset_size, length_size, base_size, index_size} - set(FIELD_SIZES):
        return None
    with_method = version in ILOC_WITH_METHOD
    wide = version >= ILOC_WIDE_COUNTS
    extent_index_size = index_size if with_method else 0
    for _ in range(min(fields.number(4 if wide else 2), MAX_ITEMS)):
        item = fields.number(4 if wide else 2)
        method = fields.number(2) & 15 if with_method else FROM_FILE
        fields.skip(2)
        base = fields.number(base_size)
        count = fields.number(2)
        if item != wanted:
            # stepped over in one go: an entry may claim 65535 extents of no bytes at all
            fields.skip(count * (extent_index_size + offset_size + length_size))
            continue
        if method != FROM_FILE or not 0 < count <= MAX_EXTENTS:
            return None
        extents = []
        for _ in range(count):
            fields.skip(extent_index_size)
            extents.append((base + fields.number(offset_size), fields.number(length_size)))
        return extents
    return None


def _read_extents(file: BinaryIO, extents: list[Extent]) -> bytes | None:
    """Return the bytes of an item, None if it is larger than capture data are or not there.

    A length of 0 would mean "the whole file", which no capture data are.
    """
    end = file.seek(0, 2)
    lengths = [length for _, length in extents]
    if sum(lengths) > MAX_BLOCK_BYTES or 0 in lengths:
        return None
    if any(offset + length > end for offset, length in extents):
        return None
    content = b""
    for offset, length in extents:
        file.seek(offset)
        content += file.read(length)
    return content


def heif_block(file: BinaryIO) -> bytes | None:
    """Return the TIFF block of the EXIF item of a HEIF file (HEIC, AVIF), or None.

    The item is found the way ISO/IEC 23008-12 lays it down: `meta` names its items in
    `iinf` and their places in `iloc`. The item begins with the distance to the TIFF block.
    """
    meta = _meta_box(file)
    if meta is None:
        return None
    parts = dict(_boxes(meta[4:]))
    if b"iinf" not in parts or b"iloc" not in parts:
        return None
    item = _exif_item(parts[b"iinf"])
    extents = None if item is None else _extents(parts[b"iloc"], item)
    content = None if extents is None else _read_extents(file, extents)
    if content is None:
        return None
    start = 4 + struct.unpack(">I", content[:4])[0]
    return content[start:] if start < len(content) else None


def png_block(file: BinaryIO) -> bytes | None:
    """Return the content of the `eXIf` chunk of a PNG file, or None."""
    if file.read(len(PNG_START)) != PNG_START:
        return None
    for _ in range(MAX_BOXES):
        head = file.read(PNG_CHUNK_HEAD)
        if len(head) < PNG_CHUNK_HEAD:
            return None
        length, kind = struct.unpack(">I4s", head)
        if kind == b"eXIf":
            return file.read(length) if length <= MAX_BLOCK_BYTES else None
        if kind == b"IEND":
            return None
        file.seek(length + PNG_CHECKSUM, 1)
    return None


def webp_block(file: BinaryIO) -> bytes | None:
    """Return the content of the `EXIF` chunk of a WebP file, or None.

    Some programs put the prefix of a JPEG segment in front of the TIFF block. It is removed.
    """
    head = file.read(RIFF_HEAD)
    if head[:4] != b"RIFF" or head[8:] != b"WEBP":
        return None
    for _ in range(MAX_BOXES):
        chunk = file.read(RIFF_CHUNK_HEAD)
        if len(chunk) < RIFF_CHUNK_HEAD:
            return None
        kind, length = struct.unpack("<4sI", chunk)
        if kind != b"EXIF":
            file.seek(length + length % 2, 1)  # chunks are padded to an even length
            continue
        if length > MAX_BLOCK_BYTES:
            return None
        block = file.read(length)
        return block.removeprefix(EXIF_PREFIX)
    return None
