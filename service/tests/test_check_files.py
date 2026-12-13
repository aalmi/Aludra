"""`./check` finds the files of the project also in an unpacked archive (tests/static/files.py)."""

from __future__ import annotations

import shutil
import unittest
from unittest import mock

from tests.static import files

PATTERNS = ["**/__pycache__", "out", "display/**/build", "display/build", "build/authorized_keys"]


class ProjectFilesTest(unittest.TestCase):
    """Without git the .gitignore files decide, with the same result as git."""

    @unittest.skipUnless(shutil.which("git"), "compares with git, which this machine lacks")
    def test_walking_finds_what_git_lists(self) -> None:
        listed = files.git("ls-files", "--cached", "--others", "--exclude-standard")
        if listed is None:
            self.skipTest("not a git checkout: nothing to compare with")
        from_git = {name for name in listed if (files.REPO / name).is_file()}
        self.assertEqual(set(files.walked_files()), from_git)

    def test_without_git(self) -> None:
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("git")):
            found = files.project_files()
            tracked = files.tracked_files()
        self.assertIn("check", found)
        self.assertIn("service/frame_service/app.py", found)
        self.assertEqual(set(found), tracked)
        self.assertFalse([name for name in found if name.startswith(("node_modules/", "out/"))])

    def test_patterns(self) -> None:
        self.assertTrue(files.ignored("service/__pycache__/a.pyc", PATTERNS))
        self.assertTrue(files.ignored("__pycache__/a.pyc", PATTERNS))
        self.assertTrue(files.ignored("out/stick-head.img", PATTERNS))
        self.assertTrue(files.ignored("display/build/x.o", PATTERNS))
        self.assertTrue(files.ignored("build/authorized_keys", PATTERNS))
        self.assertFalse(files.ignored("build/build.sh", PATTERNS))
        self.assertFalse(files.ignored("tests/out.py", PATTERNS))
