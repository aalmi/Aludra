#!/usr/bin/env -S python3 -B
"""Makes the still pictures of the phone page for the website (the display: videos.sh).

Usage: python3 website/tools/images.py <folder>   (needs cwebp: brew install webp)

<folder> holds the pictures of the phone page that `python3 -m remote.tools.shots --out <folder>`
takes from the real page with the example data of the mock service (drawn photos, Berlin,
invented networks), in every language, never pictures of a real
device. Each picture is written as WebP in the widths listed, into
website/assets/img/<language>/<name>-<width>.webp.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TARGET = REPO / "website/assets/img"
SITE = REPO / "website/src/site.json"
QUALITY = "82"
# The language the views of remote/tools/shots.mjs show without a suffix.
FIRST = "de"
# The program and the folder of the pictures.
ARGUMENTS = 2

# name on the website: (view of remote/tools/shots.mjs, widths)
PICTURES: dict[str, tuple[str, tuple[int, ...]]] = {
    "phone-widgets": ("phone-remote-widgets", (390,)),
    "phone-photos": ("phone-remote-photos-manage", (390,)),
}


def convert(source: Path, width: int, target: Path) -> None:
    """Write one WebP of the source at the given width."""
    subprocess.run(
        [
            "cwebp",
            "-quiet",
            "-q",
            QUALITY,
            "-m",
            "6",
            "-resize",
            str(width),
            "0",
            str(source),
            "-o",
            str(target),
        ],
        check=True,
    )


def source(folder: Path, view: str, language: str) -> Path:
    """Return the picture of one view in one language."""
    return folder / (f"{view}.png" if language == FIRST else f"{view}-{language}.png")


def main() -> int:
    """Convert every picture. Return the exit code."""
    if len(sys.argv) != ARGUMENTS:
        print(__doc__, file=sys.stderr)
        return 2
    if shutil.which("cwebp") is None:
        print("cwebp is missing: brew install webp", file=sys.stderr)
        return 1
    folder = Path(sys.argv[1])
    languages = json.loads(SITE.read_text(encoding="utf-8"))["languages"]
    wanted = [(language, *entry) for language in languages for entry in PICTURES.items()]
    missing = [
        str(source(folder, view, language))
        for language, _, (view, _) in wanted
        if not source(folder, view, language).is_file()
    ]
    if missing:
        hint = "missing (run python3 -m remote.tools.shots first):"
        print(hint, *missing, sep="\n  ", file=sys.stderr)
        return 1
    for language, name, (view, widths) in wanted:
        (TARGET / language).mkdir(parents=True, exist_ok=True)
        for width in widths:
            target = TARGET / language / f"{name}-{width}.webp"
            convert(source(folder, view, language), width, target)
    print(f"wrote {sum(len(widths) for *_, (_, widths) in wanted)} pictures to {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
