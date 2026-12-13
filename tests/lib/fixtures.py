"""Neutral test data, generated at run time: photos, settings and a data directory.

Nothing here comes from a real installation. Photos are synthetic colour mosaics, the
location is Berlin and every name, key and id is invented.
"""

from __future__ import annotations

import atexit
import json
import os
import random
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import Any

# Where settings and secrets lie below ALUDRA_TEST: the configuration of the data area.
CONFIGURATION = "data/configuration"
STOCK_KEY = "testschluessel"
STREET_ID = "1001"
STREET_NAME = "Marktplatz"
PHOTO_SIZES = ((2400, 1600), (1600, 2400), (2000, 2000), (2400, 1800))

SETTINGS: dict[str, Any] = {
    "interval_s": 10,
    "shuffle": True,
    "fit": "contain",
    "transition": True,
    "rotation": 0,
    "brightness": 100,
    "night_enabled": False,
    "night_from": "23:00",
    "night_until": "07:00",
    "place": {"name": "Berlin", "lat": 52.52, "lon": 13.405},
    "caption": True,
    "bar_side": "right",
    "pinned_photo": "",
}
NEWS_SOURCES = {
    "tagesschau-headlines": "tagesschau, Schlagzeilen",
    "tagesschau-business": "tagesschau, Wirtschaft",
    "tagesschau-sports": "tagesschau, Sport",
    "tagesschau-world": "tagesschau, Welt",
    "tagesschau-science": "tagesschau, Wissen",
    "heise-tech": "heise online, Tech",
    "bbc-arabic": "BBC Arabic, Schlagzeilen",
    "france24-arabic": "France 24, Schlagzeilen",
}
STOCK_NAMES = {"AAPL": "Apple", "GOOGL": "Alphabet", "NVDA": "Nvidia"}
# What the user chose for the plugins (the section `plugins` of settings.json): the six
# widgets of the first version switched on and set up for the mock sources. The key of the
# stocks lives in secrets.json (SECRETS).
PLUGINS: dict[str, dict[str, object]] = {
    "clock": {"enabled": True},
    "weather": {"enabled": True},
    "sky": {"enabled": True},
    # The sources a device had chosen before the catalog: tagesschau.de, heise, BBC, France 24.
    "news": {
        "enabled": True,
        "settings": {
            "sources": [{"value": value, "label": label} for value, label in NEWS_SOURCES.items()]
        },
    },
    "stocks": {
        "enabled": True,
        "settings": {
            "symbols": [{"value": symbol, "label": name} for symbol, name in STOCK_NAMES.items()],
        },
    },
    "waste": {
        "enabled": True,
        "settings": {"street": {"value": STREET_ID, "label": STREET_NAME}},
    },
}
SECRETS: dict[str, Any] = {"plugins": {"stocks": {"key": STOCK_KEY}}}


class MissingToolError(RuntimeError):
    """A program the tests depend on is not installed."""


def image_converter() -> str:
    """Return the image converter of this machine: ffmpeg, or sips on macOS."""
    for tool in ("ffmpeg", "sips"):
        if shutil.which(tool):
            return tool
    raise MissingToolError(
        "No image converter found. Install ffmpeg (Linux: 'sudo apt-get install ffmpeg', "
        "macOS: 'brew install ffmpeg'). On macOS the built-in 'sips' is used when present."
    )


def write_bmp(path: Path, width: int, height: int, seed: int) -> None:
    """Write a 24-bit BMP showing a mosaic of random colours.

    The cells are large (a sixteenth of the long side) so that, as in a real photo, most
    of the picture is calm: a JPEG of it shrinks roughly with its area.
    """
    rng = random.Random(seed)  # noqa: S311 - test data, not cryptography
    cell = max(4, max(width, height) // 16)
    padding = b"\x00" * (-(width * 3) % 4)
    rows = []
    for _ in range(0, height, cell):
        colours = (bytes(rng.randrange(256) for _ in range(3)) for _ in range(0, width, cell))
        row = b"".join(colour * cell for colour in colours)[: width * 3] + padding
        rows.append(row * cell)
    pixels = b"".join(rows)[: (width * 3 + len(padding)) * height]
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    path.write_bytes(header + info + pixels)


def convert_image(source: Path, target: Path, image_format: str = "jpeg") -> None:
    """Convert an image file with the converter of this machine. Raises when that fails."""
    if image_converter() == "ffmpeg":
        command = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source)]
        command += ["-q:v", "3"] if image_format == "jpeg" else []
        command += ["-frames:v", "1", "-update", "1", str(target)]
    else:
        command = ["sips", "-s", "format", image_format, str(source), "--out", str(target)]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not target.exists():
        raise RuntimeError(f"{command[0]} could not write {target.name}: {result.stderr.strip()}")


def write_jpeg(path: Path, width: int, height: int, seed: int) -> None:
    """Write a synthetic JPEG photo of the given size."""
    bitmap = path.with_suffix(".bmp")
    write_bmp(bitmap, width, height, seed)
    try:
        convert_image(bitmap, path)
    finally:
        bitmap.unlink()


def _generate_photos(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for number, (width, height) in enumerate(PHOTO_SIZES, start=1):
        write_jpeg(directory / f"bild{number}.jpg", width, height, seed=number)


def photo_cache() -> Path:
    """Return the directory holding the generated photos, creating them on first use.

    The runner sets ALUDRA_TEST_FIXTURE_CACHE so that parallel jobs share one set. A test
    started on its own generates a set for itself and removes it when the process ends.
    """
    configured = os.environ.get("ALUDRA_TEST_FIXTURE_CACHE")
    if configured:
        cache = Path(configured)
    else:
        cache = Path(tempfile.mkdtemp(prefix="aludra-photos-", dir=temp_root()))
        atexit.register(shutil.rmtree, cache, ignore_errors=True)
        os.environ["ALUDRA_TEST_FIXTURE_CACHE"] = str(cache)
    if not (cache / "complete").exists():
        _generate_photos(cache)
        (cache / "complete").write_text("1\n")
    return cache


def temp_root() -> str | None:
    """Return the directory for temporary test data, or None for the system default."""
    return os.environ.get("ALUDRA_TEST_TMP") or None


def write_data_dir(root: Path, settings: dict[str, Any] | None = None, photos: int = 4) -> None:
    """Fill `root` with what the service expects under ALUDRA_TEST: settings, secrets, photos.

    `settings` are core settings that differ from SETTINGS.
    """
    for name in (CONFIGURATION, "run", "card"):
        (root / name).mkdir(parents=True, exist_ok=True)
    document = {"core": {**SETTINGS, **(settings or {})}, "plugins": PLUGINS, "order": []}
    (root / CONFIGURATION / "settings.json").write_text(json.dumps(document), encoding="utf-8")
    secrets = root / CONFIGURATION / "secrets.json"
    secrets.write_text(json.dumps(SECRETS), encoding="utf-8")
    secrets.chmod(0o600)
    (root / "run/aludra").mkdir(parents=True, exist_ok=True)
    (root / "run/aludra/card.version").write_text("1\n")
    for source in sorted(photo_cache().glob("bild*.jpg"))[:photos]:
        shutil.copy(source, root / "card" / source.name)
