"""The clock stamp: written once the network set the clock, then daily, never from a guess."""

from __future__ import annotations

import contextlib
import io
import os
import stat
import time
import unittest
from unittest import mock

from service.frame_service.paths import Paths
from service.frame_service.system import clock_stamp
from service.frame_service.system.clock_stamp import ClockStamp
from service.frame_service.write_window import WriteWindow
from tests.lib.paths import SCRIPTS
from tests.lib.temp import temp_dir


class StopError(Exception):
    """Ends the endless loop of the stamp in a test."""


class ClockStampTest(unittest.TestCase):
    """The stamp below a test directory, with a clock the test sets."""

    def setUp(self) -> None:
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(temp_dir(self))}):
            self.path = Paths.from_environment().clock_stamp
        self.synchronised = False
        self.stamp = ClockStamp(self.path, WriteWindow(False), lambda: self.synchronised)

    def test_a_clock_not_set_by_the_network_is_not_kept(self) -> None:
        self.assertEqual(self.stamp.step(), clock_stamp.LOOK_EVERY_S)
        self.assertFalse(self.path.exists())

    def test_the_time_of_the_network_is_kept_and_again_a_day_later(self) -> None:
        self.synchronised = True
        before = time.time()
        self.assertEqual(self.stamp.step(), clock_stamp.SAVE_EVERY_S)
        self.assertGreaterEqual(self.path.stat().st_mtime, before - 1)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), clock_stamp.FILE_MODE)
        self.assertEqual(self.path.read_bytes(), b"")

    def test_a_stamp_that_cannot_be_written_is_tried_again_soon(self) -> None:
        self.synchronised = True
        self.path.parent.parent.mkdir(parents=True, exist_ok=True)
        self.path.parent.write_text("no folder")  # the data area cannot hold the stamp
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(self.stamp.step(), clock_stamp.LOOK_EVERY_S)
        self.assertIn("clock stamp", output.getvalue())

    def test_the_watch_waits_as_each_step_says(self) -> None:
        waits: list[float] = []

        def sleep(seconds: float) -> None:
            waits.append(seconds)
            self.synchronised = True
            if len(waits) == 2:  # a look, then a day
                raise StopError

        stamp = ClockStamp(self.path, WriteWindow(False), lambda: self.synchronised, sleep)
        with self.assertRaises(StopError):
            stamp.watch()
        self.assertEqual(waits, [clock_stamp.LOOK_EVERY_S, clock_stamp.SAVE_EVERY_S])

    def test_the_script_reads_the_same_file(self) -> None:
        script = (SCRIPTS / "aludra-restore-clock").read_text(encoding="utf-8")
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": ""}):
            self.assertIn(f"STAMP={Paths.from_environment().clock_stamp}\n", script)


if __name__ == "__main__":
    unittest.main()
