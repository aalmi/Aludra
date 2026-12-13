"""Capture time and GPS position from the EXIF data of a picture file.

JPEG carries them in a segment of its own, which is found here. Where they lie in HEIF (HEIC,
AVIF), PNG and WebP is in `exif_containers`. The format is told by the first bytes of the
file, never by its name. Only the few tags the frame shows are read. Anything that cannot be
read gives an empty result: a photo without capture data is simply shown without a caption.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Any, BinaryIO

from . import exif_containers

TAG_EXIF_IFD, TAG_GPS_IFD = 0x8769, 0x8825
TAG_TAKEN, TAG_CHANGED, TAG_ORIENTATION = 0x9003, 0x0132, 0x0112
TURNED_ORIENTATIONS = (5, 6, 7, 8)
TAG_LAT_REF, TAG_LAT, TAG_LON_REF, TAG_LON = 1, 2, 3, 4
MARKER_APP1, MARKERS_END = 0xE1, (0xDA, 0xD9)
MAX_ENTRIES = 200
# Real files carry a handful of segments before the picture data. A damaged or crafted file
# with countless empty ones is given up instead of being walked through in steps of 4 bytes.
MAX_SEGMENTS = 500
LENGTH_BYTES = 2
MARKER_BYTES = 4
MARKER_START = 0xFF
# OverflowError: a file names a place beyond what a file position can hold
READ_ERRORS = (OSError, struct.error, IndexError, ZeroDivisionError, ValueError, OverflowError)
HEAD_BYTES = 12
INLINE_BYTES = 4
TIME_SHAPE = re.compile(r"\d{4}:\d\d:\d\d \d\d:\d\d")
Entry = tuple[int, bytes]  # count, raw value or offset


class _Tiff:
    """The TIFF block inside the EXIF segment."""

    def __init__(self, block: bytes) -> None:
        self.block = block
        self.order = "<" if block[:2] == b"II" else ">"

    def number(self, raw: bytes) -> int:
        value: int = struct.unpack(self.order + "I", raw)[0]
        return value

    def entries(self, start: int) -> dict[int, Entry]:
        count = struct.unpack(self.order + "H", self.block[start : start + 2])[0]
        found = {}
        for index in range(min(count, MAX_ENTRIES)):
            position = start + 2 + index * 12
            tag, _, size, raw = struct.unpack(
                self.order + "HHI4s", self.block[position : position + 12]
            )
            found[tag] = (size, raw)
        return found

    def text(self, entry: Entry) -> str:
        size, raw = entry
        data = raw[:size] if size <= INLINE_BYTES else self.block[self.number(raw) :][:size]
        return data.split(b"\x00")[0].decode("ascii", "replace").strip()

    def degrees(self, entry: Entry, direction: str) -> float:
        start = self.number(entry[1])
        parts = [
            struct.unpack(self.order + "II", self.block[start + i * 8 : start + i * 8 + 8])
            for i in range(3)
        ]
        (degrees, d_base), (minutes, m_base), (seconds, s_base) = parts
        value: float = degrees / d_base + minutes / m_base / 60
        value += seconds / s_base / 3600 if s_base else 0
        return -value if direction in ("S", "W") else value


def _exif_block(file: BinaryIO) -> bytes | None:
    """Return the TIFF block of the first EXIF segment of a JPEG file, or None.

    The length field of a segment counts itself, so it is at least 2. A smaller one would turn
    the read below into one of the whole rest of the file. Being 16 bits, it limits a segment
    to 64 kB.
    """
    if file.read(2) != b"\xff\xd8":
        return None
    for _ in range(MAX_SEGMENTS):
        marker = file.read(4)
        if len(marker) < MARKER_BYTES or marker[0] != MARKER_START or marker[1] in MARKERS_END:
            return None
        length = struct.unpack(">H", marker[2:])[0] - LENGTH_BYTES
        if length < 0:
            return None
        if marker[1] != MARKER_APP1:
            file.seek(length, 1)
            continue
        block = file.read(length)
        if block[:6] == b"Exif\x00\x00":
            return block[6:]
    return None


def _capture_time(tiff: _Tiff, main: dict[int, Entry]) -> str:
    taken = ""
    if TAG_EXIF_IFD in main:
        details = tiff.entries(tiff.number(main[TAG_EXIF_IFD][1]))
        if TAG_TAKEN in details:
            taken = tiff.text(details[TAG_TAKEN])
    if not taken and TAG_CHANGED in main:
        taken = tiff.text(main[TAG_CHANGED])
    return taken[:16] if TIME_SHAPE.match(taken) and not taken.startswith("0000") else ""


def _position(tiff: _Tiff, main: dict[int, Entry]) -> tuple[float, float] | None:
    if TAG_GPS_IFD not in main:
        return None
    gps = tiff.entries(tiff.number(main[TAG_GPS_IFD][1]))
    if not all(tag in gps for tag in (TAG_LAT_REF, TAG_LAT, TAG_LON_REF, TAG_LON)):
        return None
    latitude = tiff.degrees(gps[TAG_LAT], tiff.text(gps[TAG_LAT_REF]))
    longitude = tiff.degrees(gps[TAG_LON], tiff.text(gps[TAG_LON_REF]))
    plausible = abs(latitude) <= 90 and abs(longitude) <= 180  # noqa: PLR2004 - degrees
    return (latitude, longitude) if plausible and (latitude or longitude) else None


def _block_of(file: BinaryIO) -> bytes | None:
    """Return the TIFF block of the EXIF data of a picture file of any known format, or None."""
    head = file.read(HEAD_BYTES)
    file.seek(0)
    if head[:2] == b"\xff\xd8":
        return _exif_block(file)
    if head[4:8] == b"ftyp":
        return exif_containers.heif_block(file)
    if head[:8] == exif_containers.PNG_START:
        return exif_containers.png_block(file)
    if head[:4] == b"RIFF":
        return exif_containers.webp_block(file)
    return None


def _open_tiff(path: Path, jpeg_only: bool = False) -> tuple[_Tiff, dict[int, Entry]] | None:
    with path.open("rb") as file:
        block = _exif_block(file) if jpeg_only else _block_of(file)
    if not block:
        return None
    tiff = _Tiff(block)
    return tiff, tiff.entries(tiff.number(block[4:8]))


def read_exif(path: Path) -> dict[str, Any]:
    """Return `taken` ('YYYY:MM:DD HH:MM') and `lat`/`lon` of a picture file, as far as present.

    The keys are those of the metadata files of uploaded photos. Time and position are read
    apart: a damaged position (a zero denominator) still leaves the capture time, and the
    other way round.
    """
    result: dict[str, Any] = {}
    try:
        opened = _open_tiff(path)
    except READ_ERRORS:
        return {}  # damaged or unusual capture data: the photo is shown without a caption
    if opened is None:
        return {}
    try:
        taken = _capture_time(*opened)
    except READ_ERRORS:
        taken = ""  # unreadable capture time: the photo is shown without a date
    if taken:
        result["taken"] = taken
    try:
        position = _position(*opened)
    except READ_ERRORS:
        position = None  # unreadable position: the photo is shown without a place
    if position:
        result["lat"], result["lon"] = round(position[0], 5), round(position[1], 5)
    return result


def is_turned(path: Path) -> bool:
    """Tell whether the EXIF orientation of a JPEG file swaps width and height."""
    try:
        opened = _open_tiff(path, jpeg_only=True)  # HEIF turns by a box of its own (`irot`)
        if opened is None or TAG_ORIENTATION not in opened[1]:
            return False
        tiff, main = opened
        orientation = struct.unpack(tiff.order + "H", main[TAG_ORIENTATION][1][:2])[0]
    except READ_ERRORS:
        return False  # unreadable orientation: the picture counts as upright
    return orientation in TURNED_ORIENTATIONS
