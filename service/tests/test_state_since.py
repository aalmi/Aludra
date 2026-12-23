"""A question with `?since=` right after a look is answered without building the state again."""

from __future__ import annotations

import os
import time
import unittest
from typing import Any
from unittest import mock

from service.frame_service.api_v2.state import FRESH_S
from service.frame_service.app import App
from service.frame_service.paths import Paths
from tests.lib.temp import temp_dir


class UnchangedTest(unittest.TestCase):
    """`unchanged` says yes only when it can be sure without building the state."""

    def setUp(self) -> None:
        folder = temp_dir(self)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(folder)}):
            self.app = App(Paths.from_environment())
        self.state = self.app.state

    def not_built(self) -> Any:
        """Return a patch under which building the state fails the test."""
        return mock.patch.object(self.state, "_content", side_effect=AssertionError("built"))

    def test_right_after_a_look(self) -> None:
        self.assertFalse(self.state.unchanged("1"), "nobody has looked yet")
        revision = self.state.current()["revision"]
        with self.not_built():
            self.assertTrue(self.state.unchanged(str(revision)))
            self.assertFalse(self.state.unchanged(str(revision - 1)))
            self.assertFalse(self.state.unchanged(""))

    def test_an_announced_change_needs_a_new_look(self) -> None:
        revision = self.state.current()["revision"]
        self.state.touch()
        self.assertFalse(self.state.unchanged(str(revision)))
        self.state.current()
        self.assertTrue(self.state.unchanged(str(revision)), "the touch changed nothing")

    def test_a_clock_set_by_hand_is_a_new_revision(self) -> None:
        """Otherwise the surface that set it asks with `?since=` and keeps the old time."""
        revision = self.state.current()["revision"]
        self.state.clock_was_set()
        self.assertFalse(self.state.unchanged(str(revision)))
        self.assertEqual(self.state.current()["revision"], revision + 1)
        self.assertEqual(self.state.current()["revision"], revision + 1, "once per setting")

    def test_an_old_look_counts_no_more(self) -> None:
        revision = self.state.current()["revision"]
        later = time.monotonic() + FRESH_S
        with mock.patch.object(time, "monotonic", return_value=later):
            self.assertFalse(self.state.unchanged(str(revision)))

    def test_a_schedule_of_the_full_screen_raises_the_revision_by_itself(self) -> None:
        """Nobody changes a setting at the edge: the event stream and `since` tell of it."""
        self.app.settings.change_core({"fullscreen": True, "fullscreen_schedule": True})
        seen = []
        for clock in ("17:59", "18:00", "22:59", "23:00"):
            moment = time.strptime(f"2026-12-23 {clock}", "%Y-%m-%d %H:%M")
            with mock.patch.object(time, "localtime", return_value=moment):
                state = self.state.current()
            seen.append((state["slideshow"]["fullscreen_now"], state["revision"]))
        first = seen[0][1]
        self.assertEqual(
            seen, [(False, first), (True, first + 1), (True, first + 1), (False, first + 2)]
        )


if __name__ == "__main__":
    unittest.main()
