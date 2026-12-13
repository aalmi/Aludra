"""The kernel bounds what a data part stores, also while nobody counts (plugins/files_mount.py).

Before, only the service counted: every quarter second, and not while the executor answered
the broker (a name lookup of 6 s let 35 MB through, where 16 are allowed). The kernel tests
blind the count altogether and let a data part store as fast as it can: on its own file system
the kernel stops it, and the same data part in a plain directory (the counter-proof) stores
everything. They need Linux and root. Anywhere else the module runs itself in the tools
container (`kernel_route`).
"""

from __future__ import annotations

import concurrent.futures
import errno
import os
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.plugins import files_mount
from service.frame_service.plugins.executor import FILES_REMOVED
from service.frame_service.plugins.files_limit import FILES_LIMIT_BYTES, FILES_LIMIT_COUNT
from service.tests.confinement_support import ConfinedCase, kernel_available
from service.tests.plugin_support import JournalCase
from tests.lib import kernel_route
from tests.lib.temp import temp_dir

EXECUTOR = "service.frame_service.plugins.executor"
WATCH = "service.frame_service.plugins.watch"
MEBIBYTE = 1024 * 1024
# Stores `files` files of `megabytes` each (or as many empty ones) as fast as it can, then rests.
FILLER = """
    import os, time

    def store(request):
        stored = 0
        for number in range(request["files"]):
            fd = os.open(f"file{number}", os.O_WRONLY | os.O_CREAT, 0o644)
            try:
                for _ in range(request["megabytes"]):
                    stored += os.write(fd, bytes(1024 * 1024))
            finally:
                os.close(fd)
        return stored

    def fetch(request):
        error = 0
        try:
            stored = store(request)
        except OSError as failure:
            stored, error = -1, failure.errno
        time.sleep(request["rest_s"])
        return {"data": {"stored": stored, "error": error, "entries": len(os.listdir("."))}}
"""
SMALL = """
    import pathlib

    def fetch(request):
        pathlib.Path("own.txt").write_text("mine")
        return {"data": {}}
"""
MUCH = {"files": 6, "megabytes": 6, "rest_s": 0}  # 36 MB, each file below the 8 MB of one file
MANY = {"files": FILES_LIMIT_COUNT + 100, "megabytes": 0, "rest_s": 0}


def stored_bytes(directory: Path) -> int:
    """Return what the files directly in `directory` hold together."""
    return sum(entry.stat().st_size for entry in directory.iterdir())


class Options(JournalCase):
    """The file system of one plugin: its size, and what happens when the kernel refuses it."""

    def test_a_little_more_than_the_limit_so_that_the_count_still_sees_too_much(self) -> None:
        options = dict(pair.split("=") for pair in files_mount.options(4242, 4243).split(","))
        self.assertEqual(
            (options["uid"], options["gid"], options["mode"]), ("4242", "4243", "0755")
        )
        size, entries = int(options["size"]), int(options["nr_inodes"])
        self.assertGreater(size, FILES_LIMIT_BYTES + FILES_LIMIT_COUNT * 4096, "whole pages each")
        self.assertLessEqual(size, FILES_LIMIT_BYTES + 4 * MEBIBYTE)
        self.assertGreater(entries, FILES_LIMIT_COUNT + 2, "itself, and one too many to count")
        self.assertLess(entries, FILES_LIMIT_COUNT + 20)

    def test_two_runs_preparing_one_directory_at_once_mount_it_once(self) -> None:
        directory = temp_dir(self) / "probe"
        directory.mkdir()
        mounted = threading.Event()

        def slow_mount(*_arguments: object) -> int:
            time.sleep(0.3)  # a second run would look for the mount in this time
            mounted.set()
            return 0

        system = mock.Mock()
        system.mount.side_effect = slow_mount
        with (
            mock.patch("ctypes.CDLL", return_value=system),
            mock.patch.object(Path, "is_mount", lambda _path: mounted.is_set()),
            concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool,
        ):
            done = list(pool.map(lambda _: files_mount.mount_bounded(directory, 1, 1), range(2)))
        self.assertEqual(done, [True, True])
        self.assertEqual(system.mount.call_count, 1, "a second mount lay over the first")

    def test_a_refusal_is_named_once_and_the_plain_directory_is_used(self) -> None:
        directory = temp_dir(self) / "probe"
        directory.mkdir()
        (directory / "old.txt").write_text("from before", encoding="utf-8")
        refusing = mock.Mock()
        refusing.mount.return_value = -1
        with mock.patch("ctypes.CDLL", return_value=refusing):
            self.assertFalse(files_mount.mount_bounded(directory, 1, 1))
            self.assertEqual(list(directory.iterdir()), [], "nothing would stay beneath a mount")
            (directory / "new.txt").write_text("of the next run", encoding="utf-8")
            self.assertFalse(files_mount.mount_bounded(directory, 1, 1))
        self.assertEqual(self.journal.getvalue().count("probe is not bounded by the kernel"), 1)
        self.assertEqual(refusing.mount.call_count, 1, "not tried at every run")
        self.assertTrue((directory / "new.txt").exists(), "what it stores from now on stays")
        target, kind = refusing.mount.call_args.args[1:3]
        self.assertEqual((target, kind), (os.fsencode(directory), b"tmpfs"))


class Kernel(ConfinedCase):
    """A confined data part stores into a file system of its own, as on the device."""

    def run_blind(self, name: str, request: dict[str, Any]) -> dict[str, Any]:
        """Run the filler while the service does not count at all. Return what it reports."""
        with (  # neither while it runs nor afterwards
            mock.patch(f"{EXECUTOR}.exceeds_limit", return_value=False),
            mock.patch(f"{WATCH}.exceeds_limit", return_value=False),
        ):
            outcome = self.executor().run(self.job(name, FILLER, request))
        self.assertIsNotNone(outcome.result, outcome.error)
        return dict((outcome.result or {})["data"])

    def test_the_kernel_refuses_what_goes_beyond_while_nobody_counts(self) -> None:
        seen = self.run_blind("much", MUCH)
        self.assertTrue(self.files_dir.is_mount(), "a file system of its own")
        self.assertEqual(seen["error"], errno.ENOSPC, "the data part is told: no space left")
        self.assertLessEqual(stored_bytes(self.files_dir), FILES_LIMIT_BYTES + 4 * MEBIBYTE)
        self.assertGreater(
            stored_bytes(self.files_dir), FILES_LIMIT_BYTES, "up to the limit it may"
        )

    def test_the_kernel_refuses_more_entries_while_nobody_counts(self) -> None:
        seen = self.run_blind("many", MANY)
        self.assertEqual(seen["error"], errno.ENOSPC)
        self.assertGreater(seen["entries"], FILES_LIMIT_COUNT, "up to the limit it may")
        self.assertLess(seen["entries"], FILES_LIMIT_COUNT + 20)

    def test_counter_proof_a_plain_directory_takes_everything(self) -> None:
        with mock.patch(f"{EXECUTOR}.mount_bounded", return_value=False):
            seen = self.run_blind("much", MUCH)
            self.assertEqual((seen["stored"], seen["error"]), (36 * MEBIBYTE, 0))
            self.assertEqual(self.run_blind("many", MANY)["entries"], FILES_LIMIT_COUNT + 100)
        self.assertFalse(self.files_dir.is_mount())

    def test_beyond_the_limit_it_is_still_stopped_and_tidied_up_and_runs_again(self) -> None:
        started = time.monotonic()
        outcome = self.executor().run(self.job("much", FILLER, {**MUCH, "rest_s": 8}))
        self.assertEqual(outcome.error, FILES_REMOVED)
        self.assertLess(time.monotonic() - started, 6, "stopped while it ran")
        self.assertTrue(self.files_dir.is_mount(), "the file system stays")
        self.assertEqual(list(self.files_dir.iterdir()), [], "emptied")
        again = self.executor().run(self.job("small", SMALL))
        self.assertIsNotNone(again.result, again.error)
        self.assertEqual((self.files_dir / "own.txt").read_text(encoding="utf-8"), "mine")
        self.assertEqual(self.files_dir.stat().st_uid, self.account.pw_uid)


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to mount."""

    def test_kernel_tests_pass_in_the_container(self) -> None:
        names = [name for name in dir(Kernel) if name.startswith("test_")]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the plain tests, and the kernel tests either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(loader, (Options,), Kernel, InContainer, kernel_available())
