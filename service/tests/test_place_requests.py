"""The count of place requests reaches the disk seldom and still keeps the limit of the day."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from unittest import mock

from service.frame_service import files
from service.frame_service.photos import place_requests
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir

LIMIT = 300
BLOCKS = LIMIT // place_requests.BLOCK


class CountingWindow(WriteWindow):
    """A write window that counts how often it is entered."""

    def __init__(self) -> None:
        super().__init__(active=False)
        self.openings = 0

    def __enter__(self) -> CountingWindow:
        """Count the opening."""
        self.openings += 1
        super().__enter__()
        return self


class CountWritesTest(unittest.TestCase):
    """A day of requests costs a handful of writes. A restart never gets more than the limit."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.store = self.folder / "count.json"
        self.window = CountingWindow()

    def counter(self) -> place_requests.DailyCount:
        return place_requests.DailyCount(self.store, self.window, LIMIT)

    def use_up(self, count: place_requests.DailyCount) -> int:
        """Ask until the day is used up and return how many requests that were."""
        asked = 0
        with contextlib.redirect_stdout(io.StringIO()):
            while not count.used_up() and asked <= LIMIT:
                count.add()
                asked += 1
        return asked

    def stored(self) -> int:
        return int(json.loads(self.store.read_text())["count"])

    def test_a_whole_day_opens_the_system_a_few_times(self) -> None:
        self.assertEqual(self.use_up(self.counter()), LIMIT)
        self.assertEqual(self.window.openings, BLOCKS)

    def test_power_cuts_never_exceed_the_limit(self) -> None:
        asked = 0
        for _restart in range(20):  # every run ends without `save`, as if the power failed
            count = self.counter()
            for _request in range(7):
                if not count.used_up():
                    count.add()
                    asked += 1
        self.assertTrue(self.counter().used_up(), "each run cost a block of the day")
        self.assertEqual(asked, 7 * BLOCKS)

    def test_stopping_writes_the_true_count(self) -> None:
        count = self.counter()
        for _request in range(3):
            count.add()
        self.assertEqual(self.stored(), place_requests.BLOCK)
        count.save()
        self.assertEqual((self.stored(), self.window.openings), (3, 2))
        count.save()
        self.assertEqual(self.window.openings, 2, "nothing changed, nothing written")
        self.assertEqual(self.use_up(self.counter()), LIMIT - 3)

    def test_an_unused_counter_writes_nothing_when_stopped(self) -> None:
        self.counter().save()
        self.assertEqual((self.window.openings, self.store.exists()), (0, False))

    def test_a_failed_write_is_tried_with_the_next_request(self) -> None:
        count = self.counter()
        failing = mock.patch.object(files, "write_atomic", side_effect=OSError("full"))
        with failing, contextlib.redirect_stdout(io.StringIO()):
            count.add()
        self.assertFalse(self.store.exists())
        count.add()
        self.assertEqual(self.stored(), 1 + place_requests.BLOCK)

    def test_a_new_day_begins_at_zero(self) -> None:
        with mock.patch.object(place_requests, "_today", lambda: "2026-06-24"):
            self.assertEqual(self.use_up(self.counter()), LIMIT)
        with mock.patch.object(place_requests, "_today", lambda: "2026-06-25"):
            self.assertFalse(self.counter().used_up())

    def test_a_clock_set_back_does_not_begin_the_day_again(self) -> None:
        with mock.patch.object(place_requests, "_today", lambda: "2026-06-25"):
            self.assertEqual(self.use_up(self.counter()), LIMIT)
        for earlier in ("2026-06-24", "2026-06-23"):  # a correction of the clock
            with mock.patch.object(place_requests, "_today", lambda day=earlier: day):
                self.assertTrue(self.counter().used_up(), earlier)
        with mock.patch.object(place_requests, "_today", lambda: "2026-06-25"):
            count = self.counter()
            self.assertTrue(count.used_up())
        with mock.patch.object(place_requests, "_today", lambda: "2026-06-24"):
            self.assertTrue(count.used_up(), "also without a restart")

    def test_a_clock_far_off_begins_anew(self) -> None:
        with mock.patch.object(place_requests, "_today", lambda: "2026-06-25"):
            self.use_up(self.counter())
        with mock.patch.object(place_requests, "_today", lambda: "2026-06-20"):
            self.assertFalse(self.counter().used_up(), "more than two days back")
        self.assertTrue(place_requests._is_new_day("", "2026-06-25"))
        self.assertTrue(place_requests._is_new_day("garbage", "2026-06-25"))
