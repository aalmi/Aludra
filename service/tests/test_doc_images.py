"""The pictures in docs/images: small WebP files, each one used, each one made by its tool.

docs/tools/pictures.py makes them. That every picture a page links to exists is checked
by the link test of service/tests/test_publication.py.
"""

from __future__ import annotations

import importlib.util
import re
import unittest

from tests.static.files import REPO

FOLDER = REPO / "docs/images"
TOOL = REPO / "docs/tools/pictures.py"
MAX_BYTES = 60_000
MAX_TOTAL_BYTES = 700_000
PAGES = (
    "README.md",
    "README.de.md",
    *(f"docs/{path.name}" for path in sorted((REPO / "docs").glob("*.md"))),
)
PICTURE = re.compile(r"!\[[^\]]*\]\((?:docs/)?images/([^)\s]+)\)")


def listed_pictures() -> set[str]:
    """Return the names in the table of the tool."""
    spec = importlib.util.spec_from_file_location("pictures", TOOL)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {TOOL}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return set(module.PICTURES)


class DocImagesTest(unittest.TestCase):
    """docs/images holds only small pictures that a page uses and the tool makes."""

    def setUp(self) -> None:
        self.files = sorted(path for path in FOLDER.rglob("*") if path.is_file())

    def test_every_picture_is_a_small_webp(self) -> None:
        wrong = [path.name for path in self.files if path.suffix != ".webp"]
        large = [path.name for path in self.files if path.stat().st_size > MAX_BYTES]
        self.assertEqual(wrong, [])
        self.assertEqual(large, [])
        self.assertLessEqual(sum(path.stat().st_size for path in self.files), MAX_TOTAL_BYTES)

    def test_every_picture_is_used_by_a_page(self) -> None:
        used = {
            name
            for page in PAGES
            for name in PICTURE.findall((REPO / page).read_text(encoding="utf-8"))
        }
        unused = [path.name for path in self.files if str(path.relative_to(FOLDER)) not in used]
        self.assertEqual(unused, [])

    def test_the_tool_makes_exactly_these_pictures(self) -> None:
        self.assertEqual({str(path.relative_to(FOLDER)) for path in self.files}, listed_pictures())


if __name__ == "__main__":
    unittest.main()
