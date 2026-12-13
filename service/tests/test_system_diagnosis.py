"""The diagnosis report as a background task: one at a time, and how it ended."""

from __future__ import annotations

import threading
import unittest

from service.frame_service.system.diagnosis import DiagnosisReport
from service.tests.system_samples import printed
from tests.lib.waiting import wait_until


class DiagnosisReportTest(unittest.TestCase):
    """Start, result and what happens while a report is being written."""

    def setUp(self) -> None:
        self.release = threading.Event()
        self.result = True
        self.writes = 0
        self.changes = 0
        self.report = DiagnosisReport(self.write)
        self.report.changed = self.count_change
        self.addCleanup(self.release.set)

    def write(self) -> bool:
        self.writes += 1
        self.release.wait(10)
        return self.result

    def count_change(self) -> None:
        self.changes += 1

    def finish(self) -> None:
        self.release.set()
        self.assertTrue(wait_until(lambda: self.report.status != "running", timeout=5))

    def test_nothing_asked_yet(self) -> None:
        self.assertIsNone(self.report.status)
        self.assertEqual(self.writes, 0)

    def test_written(self) -> None:
        self.report.start()
        self.assertEqual(self.report.status, "running")
        self.finish()
        self.assertEqual((self.report.status, self.changes), ("written", 1))

    def test_failed(self) -> None:
        self.result = False
        self.report.start()
        self.finish()
        self.assertEqual((self.report.status, self.changes), ("failed", 1))

    def test_only_one_at_a_time_and_again_afterwards(self) -> None:
        self.report.start()
        self.report.start()
        self.finish()
        self.assertEqual(self.writes, 1)
        self.report.start()
        self.assertTrue(wait_until(lambda: self.writes == 2, timeout=5))
        self.assertTrue(wait_until(lambda: self.report.status == "written", timeout=5))

    def test_a_writer_that_breaks_counts_as_failed_and_is_logged(self) -> None:
        def broken() -> bool:
            raise RuntimeError("card pulled")

        report = DiagnosisReport(broken)

        def run() -> None:
            report.start()
            self.assertTrue(wait_until(lambda: report.status == "failed", timeout=5))

        _, lines = printed(run)
        self.assertTrue(any("diagnosis report" in line for line in lines), lines)
