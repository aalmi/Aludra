#!/usr/bin/env -S python3 -B
"""Makes the pictures of the README and of docs/ from the still pictures of the website.

Usage: python3 website/tools/doc_images.py [--check]   (needs cwebp and dwebp: brew install webp)

Each picture of `PICTURES` is written to docs/images/ in its width. A source that has the width
already is copied as it is. The sources show the example data of the mock service only. Run it
again after the still pictures of the website were taken again (videos.sh, images.py).
With --check it only lists the pictures that are missing and exits 1 if there are any.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCES = REPO / "website/assets/img"
TARGET = REPO / "docs/images"
QUALITY = "80"

# picture in docs/images: (source below website/assets/img, width)
PICTURES: dict[str, tuple[str, int]] = {
    "home.webp": ("en/home-poster-1280.webp", 1280),
    "dock.webp": ("en/dock-poster-1280.webp", 960),
    "weather.webp": ("en/weather-poster-1280.webp", 960),
    "news.webp": ("en/news-poster-1280.webp", 960),
    "sky.webp": ("en/sky-poster-1280.webp", 960),
    "phone-photos.webp": ("en/phone-photos-390.webp", 390),
    "phone-widgets.webp": ("en/phone-widgets-390.webp", 390),
    "pairing.webp": ("en/settings-pairing-link-1280.webp", 960),
    "update.webp": ("en/dialog-update-1280.webp", 960),
    "home-arabic.webp": ("ar/home-poster-1280.webp", 960),
    # drawn by hand, not a still picture of the website (website/tools/doc-sources/)
    "install.webp": ("../../tools/doc-sources/install-steps.webp", 1280),
}


def width_of(path: Path) -> int:
    """Return the width of a WebP picture, read from its header."""
    data = path.read_bytes()[:30]
    kind = data[12:16]
    if kind == b"VP8X":
        return int.from_bytes(data[24:27], "little") + 1
    if kind == b"VP8L":
        return (int.from_bytes(data[21:25], "little") & 0x3FFF) + 1
    return int.from_bytes(data[26:28], "little") & 0x3FFF


def make(name: str, source: Path, width: int) -> None:
    """Write one picture of docs/images, copied or made smaller."""
    target = TARGET / name
    if width_of(source) == width:
        shutil.copyfile(source, target)
        return
    with tempfile.TemporaryDirectory() as folder:
        plain = Path(folder) / "plain.png"
        subprocess.run(["dwebp", "-quiet", str(source), "-o", str(plain)], check=True)
        command = ["cwebp", "-quiet", "-q", QUALITY, "-m", "6", "-resize", str(width), "0"]
        subprocess.run([*command, str(plain), "-o", str(target)], check=True)


def main(arguments: list[str]) -> int:
    """Make the pictures, or with --check list the missing ones."""
    if arguments == ["--check"]:
        missing = [name for name in PICTURES if not (TARGET / name).is_file()]
        for name in missing:
            print(f"docs/images/{name} is missing: python3 website/tools/doc_images.py")
        return 1 if missing else 0
    if arguments:
        print(__doc__, file=sys.stderr)
        return 2
    if shutil.which("cwebp") is None or shutil.which("dwebp") is None:
        print("cwebp or dwebp is missing: brew install webp", file=sys.stderr)
        return 1
    TARGET.mkdir(exist_ok=True)
    for name, (source, width) in PICTURES.items():
        make(name, SOURCES / source, width)
        print(f"docs/images/{name}: {(TARGET / name).stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
