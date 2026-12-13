"""Takes the pictures of the page for phone and computer, and compares them if asked to.

Usage (from the project directory): python3 -m remote.tools.shots [--out DIR]

Starts a headless Chrome and the service in test mode, with the plugins that go onto the device
and invented example data (remote/tools/sample_data.mjs: Berlin, invented networks. The photos
are the drawn landscapes of the display's mock, display/tests/mock_photos.py), then lets
shots.mjs open every view of the page at 390 x 844 and 1280 x 800. In DIR (default: a new
temporary directory) it leaves for every view the picture (`phone-remote-<name>.png`,
`desktop-remote-<name>.png`). With ALUDRA_REFERENCE set to a folder of reference pictures
(relative to the project directory) it also writes `compare-<...>.png` where that folder has a
picture of the same name: reference, new picture and the points that differ side by side.
Nothing is fetched from the internet. Besides: the main view, "Allgemein", the widgets and the
photos in every other language, Arabic right to left, `<format>-list-en.png`,
`<format>-general-ar.png` and so on (the website takes its pictures of the phone page from
these, website/tools/images.py).

This tool never writes into the folder of reference pictures. Needs what the browser tests
need (tests/README.md).
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from display.tests import mock_photos
from tests.lib import fixtures
from tests.lib.chrome import REMOTE_ADDRESS, REMOTE_NAME, Chrome
from tests.lib.paths import REPO
from tests.lib.stack import TIME_ZONE, ServiceStack

# A folder of reference pictures to compare with, relative to the project directory. Without it
# the pictures are only taken.
REFERENCE = os.environ.get("ALUDRA_REFERENCE", "")
# The settings of the example data that differ from those of the tests.
PLACE = {"name": "Berlin", "lat": 52.5244, "lon": 13.4105}
SETTINGS = {"brightness": 70, "night_enabled": True, "place": PLACE, "language_decided": True}
EXIF_POINTER, CAPTURE_TIME, ASCII, LONG = 0x8769, 0x9003, 2, 4


def with_capture_time(jpeg: bytes, taken: str) -> bytes:
    """Return a JPEG with its capture time ('YYYY:MM:DD HH:MM:SS') added as EXIF data."""
    text = taken.encode("ascii") + b"\0"
    header = b"II" + struct.pack("<HI", 42, 8)
    first = struct.pack("<HHHIII", 1, EXIF_POINTER, LONG, 1, 26, 0)
    second = struct.pack("<HHHIII", 1, CAPTURE_TIME, ASCII, len(text), 44, 0)
    content = b"Exif\0\0" + header + first + second + text
    segment = b"\xff\xe1" + struct.pack(">H", len(content) + 2) + content
    return jpeg[:2] + segment + jpeg[2:]


def _example_photos(data_dir: Path) -> None:
    """Replace the photos of the tests by the drawn photos of the reference pictures."""
    card = data_dir / "card"
    for photo in card.glob("*.jpg"):
        photo.unlink()
    for index, scene in enumerate(mock_photos.SCENES):
        drawn, photo = card / f"{scene.name}.png", card / f"{scene.name}.jpg"
        drawn.write_bytes(mock_photos.picture(index, "full"))
        fixtures.convert_image(drawn, photo)
        drawn.unlink()
        photo.write_bytes(with_capture_time(photo.read_bytes(), scene.taken))


def _shipped_plugins(folder: Path) -> Path:
    """Copy the plugins that go onto the device into `folder`, without the template for authors."""
    listed = subprocess.run(
        ["sh", str(REPO / "build/shipped-plugins.sh"), str(REPO / "plugins")],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    for name in listed:
        shutil.copytree(REPO / "plugins" / name, folder / name)
    return folder


def main() -> int:
    """Take the pictures and return the exit status of the Node script."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, help="directory for the pictures")
    options = parser.parse_args()
    node = shutil.which("node")
    if node is None:
        raise fixtures.MissingToolError("Node.js 22 or newer is needed.")
    out = options.out or Path(tempfile.mkdtemp(prefix="aludra-remote-shots-"))
    out.mkdir(parents=True, exist_ok=True)
    with Chrome() as chrome, tempfile.TemporaryDirectory(prefix="aludra-plugins-") as plugins:
        shipped = {"ALUDRA_PLUGINS": str(_shipped_plugins(Path(plugins)))}
        stack = ServiceStack(SETTINGS, environment=shipped, prepare=_example_photos)
        with stack:
            environment = {
                **os.environ,
                "TZ": TIME_ZONE,
                "ALUDRA_TEST_PORT": str(stack.port),
                "ALUDRA_TEST_CDP_PORT": str(chrome.port),
                "ALUDRA_TEST_DATA": str(stack.data_dir),
                "ALUDRA_TEST_PHOTOS": str(fixtures.photo_cache()),
                "ALUDRA_TEST_SCRATCH": str(stack.data_dir),
                "ALUDRA_TEST_REMOTE_NAME": REMOTE_NAME,
                "ALUDRA_TEST_REMOTE_ADDRESS": REMOTE_ADDRESS,
                **stack.browser_environment(),
                "SHOTS_OUT": str(out.resolve()),
                "SHOTS_REFERENCE": str(REPO / REFERENCE) if REFERENCE else "",
            }
            script = REPO / "remote/tools/shots.mjs"
            status = subprocess.run([node, str(script)], cwd=REPO, env=environment, check=False)
    print(f"pictures in {out}")
    return status.returncode


if __name__ == "__main__":
    sys.exit(main())
