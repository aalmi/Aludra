"""The pictures of the start and the icons are what the scripts of branding/ draw from logo.svg."""

from __future__ import annotations

import re
import subprocess
import sys

from tests.lib.checks import CheckCase
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

DRAWER = REPO / "branding/start_logo.py"
# The tile, and its copies: the icon an iPhone puts on its home screen for the page of the
# frame and for the website.
TILES = (
    "branding/logo-tile-180.png",
    "remote/page/apple-touch-icon.png",
    "website/assets/img/apple-touch-icon.png",
)
CORNERS = (
    "M12 33.2V26.6a4 4 0 0 1 4 -4H22.6M73.4 22.6H80a4 4 0 0 1 4 4V33.2"
    "M84 62.8V69.4a4 4 0 0 1 -4 4H73.4M22.6 73.4H16a4 4 0 0 1 -4 -4V62.8"
)
STAR = (
    "M48.0 28.4L50.1 43.0L59.4 36.6L53.0 45.9L67.6 48.0L53.0 50.1L59.4 59.4L50.1 53.0"
    "L48.0 67.6L45.9 53.0L36.6 59.4L43.0 50.1L28.4 48.0L43.0 45.9L36.6 36.6L45.9 43.0Z"
)
# The icon of a browser tab is 16 to 32 pixels: the same shape with a heavier stroke. The one
# deliberate exception, besides the header and footer of the website (26 pixels).
HEAVY = {
    "remote/page/icon.svg",
    "website/assets/img/icon.svg",
    "website/src/parts/header.html",
    "website/src/parts/footer.html",
    "website/src/legal.html",
}
PICTURES = REPO / "display/qml/app"


class StartLogoTest(CheckCase):
    """One file for framebuffer and display, made again anywhere."""

    def test_the_files_are_what_the_script_draws(self) -> None:
        drawn = temp_dir(self)
        subprocess.run([sys.executable, "-B", str(DRAWER), str(drawn)], check=True)
        for name in ("start-logo.png", "start-bar.png"):
            self.check(
                f"display/qml/app/{name} is drawn by branding/start_logo.py, unchanged",
                (drawn / name).read_bytes() == (PICTURES / name).read_bytes(),
                "draw them again: python3 branding/start_logo.py display/qml/app",
            )

    def test_the_tiles_are_what_the_script_draws(self) -> None:
        drawn = temp_dir(self) / "tile.png"
        subprocess.run([sys.executable, "-B", str(DRAWER), "--tile", str(drawn)], check=True)
        for name in TILES:
            self.check(
                f"{name} is drawn by branding/start_logo.py --tile, unchanged",
                drawn.read_bytes() == (REPO / name).read_bytes(),
                f"draw it again: python3 branding/start_logo.py --tile {name}",
            )

    def test_every_copy_of_the_logo_has_its_outline(self) -> None:
        for name in (
            "branding/logo-tile.svg",
            "remote/page/icon.svg",
            "website/assets/img/icon.svg",
            "website/src/parts/header.html",
            "website/src/parts/footer.html",
            "website/src/legal.html",
        ):
            text = (REPO / name).read_text(encoding="utf-8")
            width = "3.0" if name in HEAVY else "1.4"
            self.check(
                f"{name} draws the corners and the star of logo.svg",
                f'd="{CORNERS}"' in text and f'd="{STAR}"' in text,
            )
            self.check(
                f"... as lines of width {width} with round caps and joins",
                f'stroke-width="{width}"' in text
                and 'stroke-linecap="round"' in text
                and 'stroke-linejoin="round"' in text,
            )

    def test_the_picture_of_the_start_shows_the_star(self) -> None:
        text = (REPO / "branding/logo-boot.svg").read_text(encoding="utf-8")
        self.check(
            "logo-boot.svg draws the star of logo.svg as the part that appears",
            f'<path class="star" d="{STAR}"' in text and "<rect class=" not in text.split("<g")[1],
        )
        self.check("... and all four corners", text.count('class="corner"') == 4)

    def test_the_script_draws_the_logo_of_the_svg(self) -> None:
        svg = (REPO / "branding/logo.svg").read_text(encoding="utf-8")
        script = DRAWER.read_text(encoding="utf-8")
        self.check(
            "logo.svg draws the four corners and the star, as lines of width 1.4",
            f'd="{CORNERS}"' in svg
            and f'd="{STAR}"' in svg
            and 'stroke-width="1.4"' in svg
            and 'fill="none"' in svg
            and 'stroke-linecap="round"' in svg
            and 'stroke-linejoin="round"' in svg,
        )
        corners = "((12, 33.2), (12, 26.6), (16, 26.6, -1, -1), (16, 22.6), (22.6, 22.6)),\n"
        corners += "    ((73.4, 22.6), (80, 22.6), (80, 26.6, 1, -1), (84, 26.6), (84, 33.2)),\n"
        corners += "    ((84, 62.8), (84, 69.4), (80, 69.4, 1, 1), (80, 73.4), (73.4, 73.4)),\n"
        corners += "    ((22.6, 73.4), (16, 73.4), (16, 69.4, -1, 1), (12, 69.4), (12, 62.8)),"
        self.check(
            "the corners of logo.svg are those the script draws, with their stroke",
            corners in script and "RADIUS = 4" in script and "STROKE_HALF = 0.7" in script,
        )
        points = re.findall(r"([-\d.]+) ([-\d.]+)", STAR)
        listed = ",".join(f"({x},{y})" for x, y in points)
        written = "".join(script.split("STAR: tuple[Point, ...] = (")[1].split(")  #")[0].split())
        self.check(
            "the star of logo.svg is the one the script draws",
            written.removesuffix(",") == listed,
            listed,
        )
