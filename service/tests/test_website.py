"""The generated pages of the website are what website/src gives (build.py --check)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IDENTITY = "service/frame_service/kit/frame_kit/identity.py"


def check_pages(root: Path) -> subprocess.CompletedProcess[str]:
    """Run the build script of the website below `root` in its checking mode."""
    command = [sys.executable, "-B", str(root / "website/tools/build.py"), "--check"]
    return subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)


def copy_sources(root: Path) -> None:
    """Copy below `root` what the build of the website reads and the pages it compares."""
    site = json.loads((REPO / "website/src/site.json").read_text(encoding="utf-8"))
    languages = site["languages"]
    for part in ("website/src", "website/tools", *(f"website/{code}" for code in languages)):
        shutil.copytree(REPO / part, root / part)
    for name in ("website/index.html", "website/404.html", IDENTITY):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, root / name)
    for description in (REPO / "plugins").glob("*/plugin.json"):
        target = root / description.relative_to(REPO)
        target.parent.mkdir(parents=True)
        shutil.copy(description, target)


class GeneratedPagesTest(unittest.TestCase):
    """A change in website/src that was not built shows up in ./check."""

    def test_pages_are_built_from_the_sources(self) -> None:
        result = check_pages(REPO)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_stale_page_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_sources(root)
            self.assertEqual(check_pages(root).returncode, 0)
            english = root / "website/en/index.html"
            english.write_text(english.read_text(encoding="utf-8") + "<!-- by hand -->\n")
            result = check_pages(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("website/en/index.html differs from website/src", result.stdout)

    def test_a_plugin_without_icon_builds_too(self) -> None:
        # The icon of plugin.json is optional (docs/plugins.md).
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_sources(root)
            (root / "plugins/plain").mkdir()
            (root / "plugins/plain/plugin.json").write_text('{"id": "plain"}', encoding="utf-8")
            result = check_pages(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
