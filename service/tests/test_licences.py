"""Foreign works in the repository keep their licence or origin next to them."""

from __future__ import annotations

import unittest

from tests.lib.paths import REPO
from tests.static.files import project_files

FONT_ENDINGS = (".ttf", ".otf", ".woff", ".woff2")
SHARED = "rootfs/usr/local/share/aludra"
FONTS = REPO / SHARED / "schrift"
MOON_MAPS = {"plugins/sky/assets/moon-map.jpg": "plugins/sky/assets/SOURCE.txt"}
# The condition of the licence that a copy of a font never travels without it.
ACCOMPANIES = "each copy contains the above copyright notice and this license"


def tracked(*endings: str) -> list[str]:
    """Return the files of the project with one of these endings."""
    return [name for name in project_files() if name.lower().endswith(endings)]


class ForeignWorksTest(unittest.TestCase):
    """THIRD-PARTY.md: what the licences of the fonts and the moon map ask."""

    def test_every_font_lies_next_to_its_licence_text(self) -> None:
        fonts = tracked(*FONT_ENDINGS)
        self.assertTrue(fonts)
        for name in fonts:
            font = REPO / name
            family = font.stem.split("-")[0].lower()
            licences = [
                path
                for path in font.parent.glob("*.txt")
                if path.stem.lower() in (f"{family}-lizenz", f"{family}-license")
            ]
            self.assertEqual(len(licences), 1, f"{name} needs its licence text in the same folder")
            text = licences[0].read_text(encoding="utf-8", errors="replace")
            self.assertIn("Open Font License", text, licences[0].name)
            self.assertRegex(text, r"OFL-1\.1|Version 1\.1", licences[0].name)
            self.assertIn(ACCOMPANIES, " ".join(text.split()), licences[0].name)

    def test_note_in_the_root_says_that_the_fonts_stay_under_their_licence(self) -> None:
        note = " ".join((REPO / "THIRD-PARTY.md").read_text(encoding="utf-8").split())
        self.assertIn("## Licence notice ", note)
        self.assertIn("are under the SIL Open Font License 1.1 and stay under it", note)
        self.assertIn("not under the licence of Aludra", note)

    def test_moon_map_names_where_it_comes_from(self) -> None:
        for picture, origin in MOON_MAPS.items():
            self.assertTrue((REPO / picture).is_file(), picture)
            said = (REPO / origin).read_text(encoding="utf-8")
            self.assertIn("NASA", said, origin)
            self.assertIn("svs.gsfc.nasa.gov/4720", said, origin)
