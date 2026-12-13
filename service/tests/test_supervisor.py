"""Background work under supervision and the pace of repeated work."""

from __future__ import annotations

import contextlib
import io
import math
import threading
import time
import unittest

from service.frame_service import supervisor
from service.frame_service.supervisor import Pace, Supervisor, retry_pause
from tests.lib.waiting import wait_until

LONG_S = 30.0  # a sleep that a test must never sit out


class SupervisorTest(unittest.TestCase):
    """A failing thread is reported and started again. One that returns is done."""

    def setUp(self) -> None:
        self.calls = 0
        self.output = io.StringIO()
        redirect = contextlib.redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def fail_twice(self) -> None:
        self.calls += 1
        if self.calls <= 2:
            raise RuntimeError(f"failure {self.calls}")

    def test_failing_work_is_reported_and_restarted(self) -> None:
        thread = Supervisor(restart_pause_s=0.01).start("sample work", self.fail_twice)
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.calls, 3)
        journal = self.output.getvalue()
        self.assertEqual(journal.count("Traceback"), 2, journal)
        self.assertEqual(journal.count("background work 'sample work' failed"), 2, journal)
        self.assertIn("RuntimeError: failure 1", journal)
        self.assertIn("RuntimeError: failure 2", journal)

    def test_returning_work_ends_without_a_report(self) -> None:
        keeper = Supervisor()
        thread = keeper.start("nothing to do", lambda: None)
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.output.getvalue(), "")
        self.assertEqual(keeper.threads, [thread])
        self.assertEqual(thread.name, "nothing to do")
        self.assertTrue(thread.daemon)

    def test_restart_waits_for_the_pause(self) -> None:
        done = threading.Event()

        def fail_once() -> None:
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("first run")
            done.set()

        started = time.monotonic()
        Supervisor(restart_pause_s=0.3).start("slow restart", fail_once)
        self.assertTrue(done.wait(10))
        self.assertGreaterEqual(time.monotonic() - started, 0.3)

    def test_work_keeps_being_restarted(self) -> None:
        stop = threading.Event()

        def always_fail() -> None:
            self.calls += 1
            if not stop.is_set():
                raise OSError(5, "Input/output error")

        thread = Supervisor(restart_pause_s=0.001).start("stubborn", always_fail)
        self.assertTrue(wait_until(lambda: self.calls >= 20, timeout=10))
        self.assertTrue(thread.is_alive())
        stop.set()
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive())


class RetryPauseTest(unittest.TestCase):
    """The pause after failures: the base, doubled each time, at most 20 minutes."""

    def test_base_and_doubling(self) -> None:
        pauses = [retry_pause(20, failures) for failures in range(1, 6)]
        self.assertEqual(pauses, [20, 40, 80, 160, 320])
        self.assertEqual(retry_pause(20, 0), 20)
        self.assertEqual(retry_pause(2.5, 3), 10)

    def test_cap(self) -> None:
        self.assertEqual(retry_pause(20, 6), 640)
        self.assertEqual(retry_pause(20, 7), 1200)
        self.assertEqual(retry_pause(20, 10_000), 1200)
        self.assertEqual(retry_pause(5000, 1), 1200)
        self.assertEqual(retry_pause(0.001, 10_000), 0.001 * 2**supervisor.MAX_DOUBLINGS)
        self.assertEqual(supervisor.RETRY_MAX_S, 20 * 60)


class PaceTest(unittest.TestCase):
    """When repeated work is due."""

    def setUp(self) -> None:
        self.pace = Pace(retry_base_s=100)

    def sleep_ends_early(self) -> bool:
        """Sleep 'for long' and tell whether another thread's wish ended it at once."""
        started = time.monotonic()
        self.pace.sleep(LONG_S)
        return time.monotonic() - started < LONG_S / 2

    def test_due_at_once(self) -> None:
        self.assertTrue(self.pace.due())
        self.assertEqual(self.pace.failures, 0)
        self.assertEqual(self.pace.seconds_left(), supervisor.SHORTEST_WAIT_S)

    def test_succeeded(self) -> None:
        self.pace.succeeded(60)
        self.assertFalse(self.pace.due())
        self.assertTrue(59 < self.pace.seconds_left() <= 60, self.pace.seconds_left())
        self.pace.succeeded(0)
        self.assertTrue(self.pace.due())

    def test_failed_counts_from_the_start_time(self) -> None:
        self.pace.failed(time.monotonic())
        self.assertEqual(self.pace.failures, 1)
        self.assertFalse(self.pace.due())
        self.assertTrue(99 < self.pace.seconds_left() <= 100, self.pace.seconds_left())
        self.pace.failed(time.monotonic() - 150)  # the attempt itself took 150 s
        self.assertEqual(self.pace.failures, 2)
        self.assertTrue(49 < self.pace.seconds_left() <= 50, self.pace.seconds_left())
        self.pace.failed(time.monotonic() - 400)
        self.assertTrue(self.pace.due(), "the third pause of 400 s is over already")

    def test_failed_is_limited_by_latest(self) -> None:
        self.pace.failed(time.monotonic(), latest_s=5)
        self.assertTrue(4 < self.pace.seconds_left() <= 5, self.pace.seconds_left())
        self.pace.failed(time.monotonic(), latest_s=5000)
        self.assertTrue(199 < self.pace.seconds_left() <= 200, self.pace.seconds_left())

    def test_success_resets_the_failures(self) -> None:
        for _ in range(3):
            self.pace.failed(time.monotonic())
        self.pace.succeeded(10)
        self.assertEqual(self.pace.failures, 0)
        self.pace.failed(time.monotonic())
        self.assertTrue(99 < self.pace.seconds_left() <= 100, self.pace.seconds_left())

    def test_retry_soon_only_after_failure(self) -> None:
        self.pace.succeeded(600)
        self.pace.retry_soon()
        self.assertTrue(self.sleep_ends_early())
        self.assertFalse(self.pace.due(), "the last attempt succeeded: nothing to retry")
        self.pace.failed(time.monotonic())
        self.pace.retry_soon()
        self.assertTrue(self.sleep_ends_early())
        self.assertTrue(self.pace.due())
        self.assertEqual(self.pace.failures, 0, "the pauses start from the base again")

    def test_look_ends_the_sleep_without_making_work_due(self) -> None:
        self.pace.succeeded(600)
        self.pace.look()
        self.assertTrue(self.sleep_ends_early())
        self.assertFalse(self.pace.due())
        self.pace.failed(time.monotonic())
        self.pace.look()
        self.assertTrue(self.sleep_ends_early())
        self.assertFalse(self.pace.due())
        self.assertEqual(self.pace.failures, 1)

    def test_work_that_is_never_due_by_itself_waits_until_asked(self) -> None:
        pace = Pace(20.0)
        pace.succeeded(math.inf)
        self.assertEqual((pace.due(), pace.seconds_left()), (False, math.inf))
        threading.Timer(0.05, pace.look).start()
        started = time.monotonic()
        pace.sleep(pace.seconds_left())
        self.assertLess(time.monotonic() - started, LONG_S)
        self.assertFalse(pace.due())

    def test_the_clock_can_be_set_by_the_owner(self) -> None:
        now = [100.0]
        pace = Pace(20.0, lambda: now[0])
        pace.succeeded(60)
        self.assertEqual((pace.due(), pace.seconds_left()), (False, 60))
        now[0] += 60
        self.assertTrue(pace.due())
        pace.failed(now[0])
        self.assertEqual(pace.seconds_left(), 20)

    def test_a_wish_is_used_up_by_one_sleep(self) -> None:
        self.pace.failed(time.monotonic())
        self.pace.retry_soon()
        self.pace.sleep(LONG_S)
        self.pace.succeeded(600)
        started = time.monotonic()
        self.pace.sleep(0.2)
        self.assertGreaterEqual(time.monotonic() - started, 0.2)
        self.assertFalse(self.pace.due())
