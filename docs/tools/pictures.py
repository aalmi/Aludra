#!/usr/bin/env -S python3 -B
"""Makes the pictures of docs/images from the pictures docs/tools/pictures.sh takes.

Usage: python3 docs/tools/pictures.py <folder>   (needs cwebp: brew install webp)

<folder> holds the pictures of the display in shots/ and those of the phone page in remote/.
Run docs/tools/pictures.sh instead, it takes both and calls this.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TARGET = REPO / "docs/images"
QUALITY = "82"
# The program and the folder of the pictures.
ARGUMENTS = 2

# picture in docs/images: (source below the folder, width)
PICTURES: dict[str, tuple[str, int]] = {
    "home.webp": ("shots/landscape-home-en.png", 1280),
    "dock.webp": ("shots/landscape-home-controls-en.png", 960),
    "weather.webp": ("shots/landscape-large-weather-en.png", 960),
    "news.webp": ("shots/landscape-large-news-en.png", 960),
    "sky.webp": ("shots/landscape-large-sky-en.png", 960),
    "pairing.webp": ("shots/landscape-settings-pairing-link-en.png", 960),
    "update.webp": ("shots/landscape-dialog-update-en.png", 960),
    "phone-photos.webp": ("remote/phone-remote-photos-manage-en.png", 390),
    "phone-widgets.webp": ("remote/phone-remote-widgets-en.png", 390),
    "home-arabic.webp": ("shots/landscape-home-ar.png", 960),
    "de/home.webp": ("shots/landscape-home-de.png", 1280),
    "de/dock.webp": ("shots/landscape-home-controls-de.png", 960),
    "de/weather.webp": ("shots/landscape-large-weather-de.png", 960),
    "de/news.webp": ("shots/landscape-large-news-de.png", 960),
    "de/sky.webp": ("shots/landscape-large-sky-de.png", 960),
    "de/pairing.webp": ("shots/landscape-settings-pairing-link-de.png", 960),
    "de/phone-photos.webp": ("remote/phone-remote-photos-manage.png", 390),
    "de/phone-widgets.webp": ("remote/phone-remote-widgets.png", 390),
    # drawn by hand
    "install.webp": (str(REPO / "docs/tools/install-steps.webp"), 1280),
}


def make(source: Path, width: int, target: Path) -> None:
    """Write one picture as WebP at the given width."""
    command = ["cwebp", "-quiet", "-q", QUALITY, "-m", "6", "-resize", str(width), "0"]
    subprocess.run([*command, str(source), "-o", str(target)], check=True)


def main(arguments: list[str]) -> int:
    """Make every picture. Return the exit code."""
    if len(arguments) != ARGUMENTS:
        print(__doc__, file=sys.stderr)
        return 2
    if shutil.which("cwebp") is None:
        print("cwebp is missing: brew install webp", file=sys.stderr)
        return 1
    folder = Path(arguments[1]).resolve()
    for name, (source, width) in PICTURES.items():
        (TARGET / name).parent.mkdir(parents=True, exist_ok=True)
        make(folder / source, width, TARGET / name)
        print(f"docs/images/{name}: {(TARGET / name).stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
