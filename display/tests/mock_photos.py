"""Draws the example photos of the mock service: invented landscapes, no real pictures.

The scenes are simple (sky gradient, sun with a halo, four
ranges of hills), drawn without an image library and written as PNG. A drawn picture is kept
in display/build/mock-photos, where every later process finds it (`picture`).
"""

from __future__ import annotations

import hashlib
import math
import os
import struct
import zlib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

Color = tuple[int, int, int]
# Upper edge of a range of hills per column, its highest point and its lowest (as rows).
HillRange = tuple[list[float], float, float]
ZONE = ZoneInfo("Europe/Berlin")
HALO_ALPHA = 0.22
HALO_FACTOR = 1.9
SIZES = {"full": 1280, "card": 480, "thumb": 240}
# Where drawn pictures are kept between the processes of the tests (not part of the project).
KEPT = Path(__file__).resolve().parents[1] / "build" / "mock-photos"
# Where the invented photos claim to be taken: the centres of the towns they name.
POSITIONS = {"Berlin": (52.52, 13.405), "Hamburg": (53.55, 9.993), "München": (48.137, 11.575)}


@dataclass(frozen=True)
class Scene:
    """One example photo: its shape, caption and the colours it is drawn from."""

    name: str
    width: int
    height: int
    taken: str
    place: str
    sky: tuple[str, ...]
    sun: str
    sun_x: float
    sun_y: float
    sun_radius: float
    horizon: float
    hills: tuple[str, ...]

    def taken_unix(self) -> int:
        """Return the time the photo claims to be taken at, as Unix seconds."""
        local = datetime.strptime(self.taken, "%Y:%m:%d %H:%M:%S").replace(tzinfo=ZONE)
        return int(local.timestamp())

    def day(self) -> str:
        """Return the day the photo claims to be taken on (`YYYY-MM-DD`)."""
        return datetime.strptime(self.taken, "%Y:%m:%d %H:%M:%S").date().isoformat()


SCENES = (
    Scene("01-morgen-3x2", 2400, 1600, "2025:05:03 06:12:00", "Berlin",
          ("#27457a", "#e58f6b", "#f6cf9a"), "#fff1c9", 0.68, 0.56, 0.07, 0.6,
          ("#6f6f9c", "#4d5486", "#2e3a66", "#1b2647")),
    Scene("02-see-hoch-2x3", 1600, 2400, "2025:07:19 14:30:00", "Berlin",
          ("#2f7fc4", "#7fc1ea", "#d9f0fb"), "#ffffff", 0.3, 0.2, 0.06, 0.55,
          ("#6ea58c", "#3f8a73", "#2a6d68", "#1d5560")),
    Scene("03-abend-16x9", 2400, 1350, "2025:08:23 20:41:00", "Hamburg",
          ("#2a1e52", "#b0457a", "#f79a5a", "#ffd98a"), "#ffe9b0", 0.5, 0.66, 0.09, 0.68,
          ("#6b3466", "#48244f", "#2c1638", "#170b21")),
    Scene("04-wueste-4x3", 2400, 1800, "2024:10:12 11:05:00", "",
          ("#3b8bd0", "#a9d4ee", "#f3e3c2"), "#fffbe6", 0.78, 0.22, 0.05, 0.58,
          ("#e2b877", "#cf9a55", "#b77a3d", "#94592b")),
    Scene("05-nacht-hoch-3x4", 1500, 2000, "2025:01:11 22:20:00", "München",
          ("#070b1f", "#14204a", "#2b3f78"), "#eef2ff", 0.7, 0.18, 0.055, 0.62,
          ("#22305c", "#182446", "#101933", "#0a1022")),
    Scene("06-wald-quadrat", 2000, 2000, "2025:04:21 16:48:00", "Dresden",
          ("#69b6d8", "#bfe3e6", "#eef6d8"), "#fffde0", 0.25, 0.25, 0.06, 0.5,
          ("#8fc27a", "#5fa560", "#3d8650", "#256341")),
    Scene("07-schnee-3x2", 2400, 1600, "2025:02:08 13:15:00", "Garmisch-Partenkirchen",
          ("#4a86c7", "#a8cdea", "#e9f3fa"), "#ffffff", 0.82, 0.3, 0.045, 0.52,
          ("#dfe9f3", "#c2d3e6", "#9db5d3", "#7896bd")),
    Scene("08-kueste-3x2", 2400, 1600, "2025:09:14 18:02:00", "Rügen",
          ("#1e5a9a", "#5aa6d6", "#f4c98f"), "#ffe2a8", 0.4, 0.5, 0.08, 0.64,
          ("#3f7fa6", "#2f6a93", "#22557d", "#173f63")),
)  # fmt: skip


def photo_id(index: int) -> str:
    """Return the id of example photo `index`: 24 hex characters as the service forms them."""
    return f"{index + 1:024d}"


def entries(count: int) -> list[dict[str, Any]]:
    """Return the first `count` example photos as `GET /api/v2/photos` lists them."""
    listed = []
    for index in range(count):
        scene = SCENES[index % len(SCENES)]
        width, height = scaled_size(scene, "full")
        listed.append({
            "id": photo_id(index), "taken": scene.taken_unix(), "day": scene.day(),
            "place": scene.place or None, "width": width, "height": height, "source": "internal",
        })  # fmt: skip
    return listed


def page(count: int, offset: int, limit: int, unlisted: list[int]) -> dict[str, Any]:
    """Return a page of `GET /api/v2/photos`: `limit` photos from `offset` on, of `count`.

    Positions named in `unlisted` count in `total` and take their place in the page, but are left
    out of it, as the service leaves out a photo that has just vanished: such a page is short.
    """
    listed = list(enumerate(entries(count)))[offset : offset + limit]
    photos = [entry for position, entry in listed if position not in unlisted]
    return {"total": count, "offset": offset, "photos": photos}


def details(identifier: str, count: int) -> dict[str, Any] | None:
    """Return one example photo as `GET /api/v2/photos/<id>` describes it. None if unknown."""
    index = int(identifier) - 1 if identifier.isdigit() else -1
    if not 0 <= index < count:
        return None
    scene = SCENES[index % len(SCENES)]
    latitude, longitude = POSITIONS.get(scene.place, (None, None))
    return {
        "id": photo_id(index), "taken": scene.taken_unix(), "place": scene.place or None,
        "lat": latitude, "lon": longitude, "colors": [*scene.sky[:2], *scene.hills[:2]],
    }  # fmt: skip


def rgb(text: str) -> Color:
    """Return the colour of a '#rrggbb' text."""
    return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)


def mix(first: Color, second: Color, share: float) -> Color:
    """Return the colour `share` of the way from `first` to `second`."""
    return (
        round(first[0] + (second[0] - first[0]) * share),
        round(first[1] + (second[1] - first[1]) * share),
        round(first[2] + (second[2] - first[2]) * share),
    )


def sky_color(scene: Scene, y: int, height: int) -> Color:
    """Return the colour of the sky gradient in row `y`."""
    stops = [rgb(text) for text in scene.sky]
    position = min(1.0, y / (height * (scene.horizon + 0.1))) * (len(stops) - 1)
    lower = min(int(position), len(stops) - 2)
    return mix(stops[lower], stops[lower + 1], position - lower)


def hill_tops(scene: Scene, layer: int, width: int, height: int) -> list[float]:
    """Return the upper edge of one range of hills for every column."""
    base = height * (scene.horizon + layer * (1 - scene.horizon) / len(scene.hills))
    turn = 2 * math.pi
    tops = []
    for x in range(width):
        at = x / width
        # The phases follow the generator of the reference pictures, which derived them from the
        # full pixel size.
        long_wave = math.sin(at * turn * (1 + layer * 0.6) + layer * 1.7 + scene.width / 500)
        short_wave = math.sin(at * turn * (2.3 + layer) + scene.height / 300)
        tops.append(base + long_wave * height * 0.034 + short_wave * height * 0.017)
    return tops


def blend_span(row: list[Color], center: float, reach: float, color: Color, alpha: float) -> None:
    """Blend `color` into the pixels of `row` within `reach` around `center`."""
    for x in range(
        max(0, math.ceil(center - reach)), min(len(row), math.floor(center + reach) + 1)
    ):
        row[x] = mix(row[x], color, alpha)


def draw_sun(scene: Scene, row: list[Color], y: int, width: int, height: int) -> None:
    """Draw the part of the sun and its halo that lies in row `y`."""
    radius = min(width, height) * scene.sun_radius
    distance = y + 0.5 - height * scene.sun_y
    for reach, alpha in ((radius * HALO_FACTOR, HALO_ALPHA), (radius, 1.0)):
        if abs(distance) < reach:
            half = math.sqrt(reach * reach - distance * distance)
            blend_span(row, width * scene.sun_x, half, rgb(scene.sun), alpha)


def draw_hills(scene: Scene, row: list[Color], y: int, ranges: list[HillRange]) -> None:
    """Draw the hills into row `y`, the nearest range last. Edges are smoothed."""
    for layer, (edge, highest, lowest) in enumerate(ranges):
        color = rgb(scene.hills[layer])
        if y + 1 <= highest:
            continue
        if y >= lowest:
            row[:] = [color] * len(row)
            continue
        for x, top in enumerate(edge):
            cover = y + 1 - top
            if cover >= 1:
                row[x] = color
            elif cover > 0:
                row[x] = mix(row[x], color, cover)


def png(rows: list[bytes], width: int) -> bytes:
    """Return the rows of RGB pixels as a PNG file."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, len(rows), 8, 2, 0, 0, 0)
    pixels = zlib.compress(b"".join(b"\0" + row for row in rows), 3)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")
    )


def scaled_size(scene: Scene, size: str) -> tuple[int, int]:
    """Return width and height of a scene in one of the sizes the service offers."""
    long_side = SIZES.get(size, SIZES["full"])
    factor = long_side / max(scene.width, scene.height)
    return round(scene.width * factor), round(scene.height * factor)


def draw(index: int, size: str) -> bytes:
    """Draw example photo `index` as PNG in the given size. Takes seconds: see `picture`."""
    scene = SCENES[index % len(SCENES)]
    width, height = scaled_size(scene, size)
    edges = [hill_tops(scene, layer, width, height) for layer in range(len(scene.hills))]
    ranges = [(edge, min(edge), max(edge)) for edge in edges]
    rows = []
    for y in range(height):
        row = [sky_color(scene, y, height)] * width
        draw_sun(scene, row, y, width, height)
        draw_hills(scene, row, y, ranges)
        rows.append(bytes(value for pixel in row for value in pixel))
    return png(rows, width)


def kept_file(index: int, size: str) -> Path:
    """Return where the drawn picture is kept. The name changes with this file (how it draws)."""
    version = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]
    long_side = SIZES.get(size, SIZES["full"])
    return KEPT / f"{version}-{index % len(SCENES)}-{long_side}.png"


def _keep(kept: Path, drawn: bytes) -> None:
    """Keep a drawn picture for the next process. Pictures of an older drawing go."""
    try:
        kept.parent.mkdir(parents=True, exist_ok=True)
        for other in kept.parent.glob("*.png"):
            if other.name.split("-")[0] != kept.name.split("-")[0]:
                other.unlink(missing_ok=True)
        # Complete or not there: another process may read the file at any moment.
        unfinished = kept.with_name(f"{kept.name}.{os.getpid()}.part")
        unfinished.write_bytes(drawn)
        unfinished.replace(kept)
    except OSError:
        return  # a project that cannot be written to: every process draws for itself


@lru_cache(maxsize=64)
def picture(index: int, size: str) -> bytes:
    """Return example photo `index` as PNG in the given size.

    Drawing one takes seconds, on a busy machine longer than the display waits for a photo, and
    every test job has a mock of its own: a picture is drawn once, kept in display/build and
    read from there by every process after.
    """
    kept = kept_file(index, size)
    try:
        return kept.read_bytes()
    except OSError:
        drawn = draw(index, size)
    _keep(kept, drawn)
    return drawn


def _one(wanted: tuple[int, str]) -> int:
    return len(picture(*wanted))


def draw_all(workers: int) -> None:
    """Draw every example photo in every size that is not kept yet, `workers` at a time."""
    missing = [
        (index, size)
        for index in range(len(SCENES))
        for size in SIZES
        if not kept_file(index, size).exists()
    ]
    if missing:
        with ProcessPoolExecutor(max_workers=max(1, min(workers, len(missing)))) as pool:
            list(pool.map(_one, missing))
