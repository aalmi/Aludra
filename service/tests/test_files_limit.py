"""The limit of what a data part stores holds however its files are laid out.

Directories did not count, a tree deeper than Python's recursion broke the count with an error
nobody caught (and the data part ran on), and a path too long to read counted as "not too
much".
"""

from __future__ import annotations

import os
import resource
import time
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service.plugins import files_limit
from service.frame_service.plugins.executor import FILES_REMOVED
from service.frame_service.plugins.files_limit import FILES_LIMIT_COUNT, exceeds_limit, remove_files
from service.tests.plugin_support import JournalCase
from service.tests.runner_support import HANG_WITH_CHILD, RunnerCase, alive
from tests.lib.temp import temp_dir

DEEPER_THAN_RECURSION = 1100
OPEN_FILES = 256  # far fewer than levels of DEEPER_THAN_RECURSION


def deep_tree(case: unittest.TestCase, top: Path, levels: int) -> None:
    """Create directories nested `levels` deep, one below the other, whatever the path length.

    Removed at the end of the test without recursion (`shutil.rmtree` fails on it).
    """
    case.addCleanup(remove_files, top)
    fd = os.open(top, os.O_RDONLY)
    try:
        for _ in range(levels):
            os.mkdir("d", dir_fd=fd)
            inner = os.open("d", os.O_RDONLY, dir_fd=fd)
            os.close(fd)
            fd = inner
    finally:
        os.close(fd)


class Counting(JournalCase):
    """What counts towards the limit."""

    def setUp(self) -> None:
        super().setUp()
        self.files = temp_dir(self) / "files"
        self.files.mkdir()

    def test_a_few_files_are_within_the_limit(self) -> None:
        (self.files / "sub").mkdir()
        (self.files / "sub/one.json").write_text("{}", encoding="utf-8")
        self.assertFalse(exceeds_limit(self.files))

    def test_directories_count_like_files(self) -> None:
        for number in range(FILES_LIMIT_COUNT):
            (self.files / f"d{number}").mkdir()
        (self.files / "one.json").write_text("{}", encoding="utf-8")
        self.assertTrue(exceeds_limit(self.files))

    def test_a_tree_deeper_than_recursion_is_too_much(self) -> None:
        deep_tree(self, self.files, DEEPER_THAN_RECURSION)
        self.assertTrue(exceeds_limit(self.files))

    def test_a_tree_deeper_than_the_depth_limit_is_too_much(self) -> None:
        deep_tree(self, self.files, files_limit.DEPTH_MAX + 1)
        self.assertTrue(exceeds_limit(self.files))
        shallow = temp_dir(self)
        deep_tree(self, shallow, files_limit.DEPTH_MAX)
        self.assertFalse(exceeds_limit(shallow))

    def test_what_cannot_be_read_is_too_much(self) -> None:
        refused = OSError(63, "File name too long")
        with mock.patch.object(files_limit, "_entries", side_effect=refused):
            self.assertTrue(exceeds_limit(self.files))

    def test_a_deep_tree_is_removed_completely(self) -> None:
        # Fewer open files than levels: a service under systemd may open 1024, and the removal
        # held one for each level until it failed with "Too many open files".
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(OPEN_FILES, hard), hard))
        self.addCleanup(resource.setrlimit, resource.RLIMIT_NOFILE, (soft, hard))
        deep_tree(self, self.files, DEEPER_THAN_RECURSION)
        (self.files / "file").write_text("x", encoding="utf-8")
        remove_files(self.files)
        self.assertFalse(self.files.exists())
        remove_files(self.files)  # gone already: nothing to do

    def test_a_directory_without_search_right_is_removed_too(self) -> None:
        # Not as root, the way back up needs the search right on the directory below.
        (self.files / "closed").mkdir()
        (self.files / "closed").chmod(0o400)
        remove_files(self.files)
        self.assertFalse(self.files.exists())

    def test_a_directory_that_is_not_there_holds_nothing(self) -> None:
        self.assertFalse(exceeds_limit(self.files / "never-made"))

    def test_an_entry_that_vanishes_while_counting_holds_nothing(self) -> None:
        (self.files / "gone").mkdir()
        real = files_limit._entries

        def vanishing(path: str) -> list[os.DirEntry[str]]:
            found = real(path)
            if (self.files / "gone").exists():
                (self.files / "gone").rmdir()
            return found

        with mock.patch.object(files_limit, "_entries", side_effect=vanishing):
            self.assertFalse(exceeds_limit(self.files))


DEEP_STORE = """
    import os, time

    def fetch(request):
        fd = os.open(".", os.O_RDONLY)
        for _ in range(1100):
            os.mkdir("d", dir_fd=fd)
            inner = os.open("d", os.O_RDONLY, dir_fd=fd)
            os.close(fd)
            fd = inner
        time.sleep(30)
        return {"data": {}}
"""

# A search that stores `files` files of 6 MB each.
STORING_SEARCH = """
    def search(request):
        for number in range(request["files"]):
            with open(f"file{number}", "wb") as file:
                file.write(bytes(6 * 1024 * 1024))
        return {"results": []}
"""


class WhileRunning(RunnerCase):
    """The executor stops a data part by the limit and ends it whatever goes wrong."""

    def test_a_deep_tree_stops_the_run(self) -> None:
        self.addCleanup(remove_files, self.files_dir)
        started = time.monotonic()
        outcome = self.run_plugin(DEEP_STORE)
        self.assertEqual(outcome.error, FILES_REMOVED)
        self.assertLess(time.monotonic() - started, 15, "stopped long before its 30 s were over")
        self.assertFalse(self.files_dir.exists(), "and tidied up, however deep")

    def test_a_search_that_stored_too_much_leaves_nothing_for_the_next_run(self) -> None:
        # Before, only a fetch tidied up: every further search was stopped at once for the
        # files the first one left, until the next fetch of the plugin.
        outcome = self.run_plugin(STORING_SEARCH, {"files": 3}, function="search")
        self.assertEqual(outcome.error, FILES_REMOVED)
        self.assertIsNone(outcome.result)
        self.assertFalse(self.files_dir.exists(), "removed after the search")
        again = self.run_plugin(STORING_SEARCH, {"files": 1}, function="search")
        self.assertEqual(again.result, {"results": []}, again.error)

    def test_an_error_while_watching_still_ends_the_data_part(self) -> None:
        broken = mock.patch(
            "service.frame_service.plugins.watch.exceeds_limit",
            side_effect=[False] * 8 + [RuntimeError("broken count")],
        )
        with broken, self.assertRaises(RuntimeError):
            self.run_plugin(HANG_WITH_CHILD, {"hang": True})
        pids = [int(pid) for pid in (self.files_dir / "pids").read_text().split()]
        deadline = time.monotonic() + 5
        while any(alive(pid) for pid in pids) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertFalse([pid for pid in pids if alive(pid)], "the data part was left running")
