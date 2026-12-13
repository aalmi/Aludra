"""Hand-made image files and the surroundings of the photo modules, for their tests.

The files hold just enough bytes for the code that reads headers and EXIF data. None of
them is a picture a converter could open. Positions and times are invented. The one real
picture is HEIC: no converter on Linux can write that format, so it is a file of the project.
"""

from __future__ import annotations

import functools
import os
import shutil
import struct
import subprocess
from pathlib import Path
from unittest import mock

from service.frame_service.device import PhotoSizes
from service.frame_service.paths import Paths
from service.frame_service.photos.places import Pace, PlaceNames
from service.frame_service.photos.store import PhotoStore
from service.frame_service.write_window import WriteWindow

SIZES = PhotoSizes(full_edge_px=1600, card_edge_px=640, thumbnail_edge_px=320)
JPEG_START = b"\xff\xd8\xff"
PNG_START = b"\x89PNG\r\n\x1a\n"
# HEIC as an iPhone stores photos: a mosaic of random colours (tests/lib/fixtures.write_bmp,
# 640 x 480, seed 9) written by macOS sips, no EXIF data of a camera, nothing real in it.
HEIC = Path(__file__).parent / "data/mosaic-640x480.heic"
# HEIC in 512 x 512 tiles, as an iPhone stores every photo larger than one tile: four plain
# quarters (red, blue / green, white) of 1200 x 900, written by macOS sips from a drawn BMP.
HEIC_TILES = Path(__file__).parent / "data/quadrants-1200x900.heic"
# The mosaic above with invented capture data (6.5.2024 10:11, the position BERLIN below): put
# into a JPEG as an EXIF segment, then written as HEIC by macOS sips, which keeps them the way
# a camera stores them (an item of type Exif).
HEIC_CAPTURE = Path(__file__).parent / "data/capture-640x480.heic"
HEIC_UNREADABLE = "this ffmpeg cannot read HEIC (ffmpeg 7.1 can, as on the device)"


@functools.lru_cache(maxsize=1)
def converter_reads_heic() -> bool:
    """Tell whether the image converter of this machine reads HEIC (sips on macOS always does)."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return shutil.which("sips") is not None
    command = [
        ffmpeg,
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(HEIC),
        "-frames:v",
        "1",
        "-f",
        "null",
        "-",
    ]
    return subprocess.run(command, capture_output=True, timeout=60, check=False).returncode == 0


ASCII, SHORT, LONG, RATIONAL = 2, 3, 4, 5
INLINE_BYTES = 4
Field = tuple[int, int, int, bytes]  # tag, type, count, value
Position = tuple[tuple[int, int, float], str, tuple[int, int, float], str]
BERLIN: Position = ((52, 31, 12.0), "N", (13, 24, 18.0), "E")
BERLIN_DEGREES = (52.52, 13.405)


def paths_below(root: Path, **environment: str) -> Paths:
    """Return the paths of a service working below `root` (ALUDRA_TEST), with small free limit."""
    values = {"ALUDRA_TEST": str(root), "ALUDRA_FREE_MIN": "1000", **environment}
    with mock.patch.dict(os.environ, values):
        return Paths.from_environment()


def open_window() -> WriteWindow:
    """Return a write window for a system that is writable anyway."""
    return WriteWindow(active=False)


class RecordingPlaces(PlaceNames):
    """Place names without a network source: answers a fixed name and notes the questions."""

    def __init__(self, root: Path, name: str = "") -> None:
        """Create the stand-in. `name` is the answer for every position."""
        stores = (root / "place-names.json", root / "place-requests.json")
        super().__init__(*stores, open_window(), "", Pace(), lambda: ("de", "de"))
        self.name = name
        self.asked: list[tuple[float, float, float]] = []

    def name_for(self, latitude: float, longitude: float, wait_s: float = 0.0) -> str:
        """Return the fixed name."""
        self.asked.append((latitude, longitude, wait_s))
        return self.name


def photo_store(root: Path, **environment: str) -> PhotoStore:
    """Return a photo store working below `root`."""
    paths = paths_below(root, **environment)
    return PhotoStore(paths, SIZES, open_window(), RecordingPlaces(root))


def _text(tag: int, text: str) -> Field:
    data = text.encode("ascii") + b"\x00"
    return tag, ASCII, len(data), data


def _degrees(order: str, tag: int, parts: tuple[int, int, float], seconds_base: int) -> Field:
    seconds = round(parts[2] * seconds_base)
    data = struct.pack(order + "6I", parts[0], 1, parts[1], 1, seconds, seconds_base)
    return tag, RATIONAL, 3, data


def _directory_size(fields: list[Field]) -> int:
    return 2 + 12 * len(fields) + 4


def _pack(order: str, directories: list[list[Field]]) -> bytes:
    """Lay out image file directories one after the other, long values behind them."""
    data_start = 8 + sum(_directory_size(fields) for fields in directories)
    packed, data = b"", b""
    for fields in directories:
        packed += struct.pack(order + "H", len(fields))
        for tag, kind, count, value in fields:
            inline = value.ljust(INLINE_BYTES, b"\x00")
            if len(value) > INLINE_BYTES:
                inline = struct.pack(order + "I", data_start + len(data))
                data += value
            packed += struct.pack(order + "HHI4s", tag, kind, count, inline)
        packed += b"\x00" * 4
    start = b"II*\x00" if order == "<" else b"MM\x00*"
    return start + struct.pack(order + "I", 8) + packed + data


def tiff_block(  # noqa: PLR0913 - one call describes one set of capture data
    order: str = "<",
    *,
    taken: str = "",
    changed: str = "",
    position: Position | None = None,
    orientation: int = 0,
    seconds_base: int = 100,
) -> bytes:
    """Return the TIFF block of an EXIF segment holding the given capture data."""
    details = [_text(0x9003, taken)] if taken else []
    gps: list[Field] = []
    if position:
        latitude, north_south, longitude, east_west = position
        gps = [
            _text(1, north_south),
            _degrees(order, 2, latitude, seconds_base),
            _text(3, east_west),
            _degrees(order, 4, longitude, seconds_base),
        ]
    main = [(0x0112, SHORT, 1, struct.pack(order + "H", orientation))] if orientation else []
    main += [_text(0x0132, changed)] if changed else []
    pointers = [tag for tag, fields in ((0x8769, details), (0x8825, gps)) if fields]
    start = 8 + _directory_size(main) + 12 * len(pointers)
    for tag, fields in ((0x8769, details), (0x8825, gps)):
        if fields:
            main.append((tag, LONG, 1, struct.pack(order + "I", start)))
            start += _directory_size(fields)
    return _pack(order, [main, *(fields for fields in (details, gps) if fields)])


def segment(marker: int, content: bytes) -> bytes:
    """Return one JPEG segment."""
    return struct.pack(">BBH", 0xFF, marker, len(content) + 2) + content


def exif_segment(tiff: bytes) -> bytes:
    """Return the JPEG segment that carries a TIFF block as EXIF data."""
    return segment(0xE1, b"Exif\x00\x00" + tiff)


def jpeg_file(width: int = 640, height: int = 480, tiff: bytes = b"", frame: int = 0xC0) -> bytes:
    """Return the headers of a JPEG file: JFIF, optional EXIF data, the frame with the size."""
    content = b"\xff\xd8" + segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    if tiff:
        content += exif_segment(tiff)
    # A comment as the segment to skip. Not an (empty) Huffman table: virus scanners take a
    # JPEG file with a malformed one for an attack and delete it under the test's hands.
    content += segment(0xFE, b"sample")
    components = b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    content += segment(frame, struct.pack(">BHHB", 8, height, width, 3) + components)
    return content + b"\xff\xd9"


def with_exif(jpeg: bytes, tiff: bytes) -> bytes:
    """Return a real JPEG file with EXIF data put in front of its other segments."""
    return jpeg[:2] + exif_segment(tiff) + jpeg[2:]


def png_file(width: int, height: int, tiff: bytes = b"") -> bytes:
    """Return the beginning of a PNG file of the given size, with EXIF data if given."""
    start = PNG_START + struct.pack(">I4sII", 13, b"IHDR", width, height) + b"\x08\x02\x00\x00\x00"
    if not tiff:
        return start
    return start + bytes(4) + struct.pack(">I4s", len(tiff), b"eXIf") + tiff + bytes(4)


def box(kind: bytes, content: bytes) -> bytes:
    """Return one box of a HEIF file."""
    return struct.pack(">I4s", 8 + len(content), kind) + content


def heif_file(tiff: bytes, version: int = 1, item_type: bytes = b"Exif", method: int = 0) -> bytes:
    """Return a HEIF file whose item 2 holds `tiff` as EXIF data (`version` of the `iloc` box)."""
    item = struct.pack(">I", 6) + b"Exif\x00\x00" + tiff
    entry = box(b"infe", struct.pack(">IHH4s", 2 << 24, 2, 0, item_type) + b"\x00")
    item_infos = box(b"iinf", struct.pack(">IH", 0, 1) + entry)
    start = box(b"ftyp", b"heic\x00\x00\x00\x00mif1heic")
    wide = version >= 2  # noqa: PLR2004 - the version from which counts are 4 bytes
    counts = ">I" if wide else ">H"
    place = struct.pack(counts, 1) + struct.pack(counts, 2)  # one item, its number
    place += struct.pack(">H", method) if version else b""
    place += struct.pack(">HH", 0, 1)  # data reference, one extent
    head = struct.pack(">IH", version << 24, 0x4400) + place
    meta_size = 8 + 4 + len(item_infos) + 8 + len(head) + 8
    offset = len(start) + meta_size + 8
    locations = box(b"iloc", head + struct.pack(">II", offset, len(item)))
    meta = box(b"meta", bytes(4) + item_infos + locations)
    return start + meta + box(b"mdat", item)


def gif_file(width: int, height: int, version: bytes = b"GIF89a") -> bytes:
    """Return the beginning of a GIF file of the given size."""
    return version + struct.pack("<HH", width, height) + b"\x00\x00\x00"


def webp_file(width: int, height: int, chunk: bytes) -> bytes:
    """Return the beginning of a WebP file (`chunk`: b'VP8X', b'VP8 ' or b'VP8L')."""
    if chunk == b"VP8X":
        size = (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
        body = struct.pack("<I4s", 10, b"\x00" * 4) + size
    elif chunk == b"VP8 ":
        body = struct.pack("<I3s3sHH", 30, b"\x00" * 3, b"\x9d\x01\x2a", width, height)
    else:
        bits = (width - 1) | ((height - 1) << 14)
        body = struct.pack("<IBI", 30, 0x2F, bits)
    return b"RIFF" + struct.pack("<I", 4 + 4 + len(body)) + b"WEBP" + chunk + body + b"\x00" * 8


def webp_with_exif(tiff: bytes) -> bytes:
    """Return a WebP file with an odd chunk to skip in front of its EXIF data."""
    chunks = b"ICCP" + struct.pack("<I", 3) + b"abc\x00" + b"EXIF" + struct.pack("<I", len(tiff))
    return b"RIFF" + struct.pack("<I", 4 + len(chunks) + len(tiff)) + b"WEBP" + chunks + tiff
