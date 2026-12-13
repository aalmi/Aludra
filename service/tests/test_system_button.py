"""What a press on the power button means: short, long, a bouncing contact, a press-only driver."""

from __future__ import annotations

import unittest

from service.frame_service.system import button
from service.frame_service.system.button import BOUNCE_S, DOUBLE_PRESS_S, PressJudge

LONG_S = 1.0


class Recorder:
    """A judge and what it told, in order."""

    def __init__(self, reports_release: bool = True) -> None:
        self.told: list[str] = []
        self.judge = PressJudge(
            LONG_S,
            reports_release,
            lambda: self.told.append("short"),
            lambda: self.told.append("long"),
        )

    def events(self, *steps: tuple[str, float]) -> list[str]:
        """Feed `("down"|"up"|"tick", time)` steps. Return what was told."""
        for step, now in steps:
            if step == "tick":
                self.judge.tick(now)
            else:
                self.judge.key(step == "down", now)
                self.judge.tick(now)
        return self.told


class PressJudgeTest(unittest.TestCase):
    """A driver that reports pressing and letting go (the Winpad X9)."""

    def test_short_press_is_told_once_the_contact_has_settled(self) -> None:
        recorder = Recorder()
        self.assertEqual(recorder.events(("down", 0.0), ("up", 0.2)), [])
        self.assertEqual(recorder.events(("tick", 0.2 + BOUNCE_S + 1e-9)), ["short"])
        self.assertEqual(recorder.events(("tick", 5.0)), ["short"], "told once")

    def test_long_press_is_told_while_the_button_is_held(self) -> None:
        recorder = Recorder()
        self.assertEqual(recorder.events(("down", 10.0), ("tick", 10.0 + LONG_S - 0.001)), [])
        self.assertEqual(recorder.events(("tick", 10.0 + LONG_S)), ["long"], "not only when let go")
        self.assertEqual(recorder.events(("tick", 14.0), ("up", 15.0), ("tick", 16.0)), ["long"])

    def test_let_go_just_before_the_threshold_is_short(self) -> None:
        recorder = Recorder()
        told = recorder.events(("down", 0.0), ("up", LONG_S - 0.01), ("tick", LONG_S + 1))
        self.assertEqual(told, ["short"])

    def test_bouncing_contact_is_one_press(self) -> None:
        recorder = Recorder()
        pressing = [("down", 0.0), ("up", 0.005), ("down", 0.01), ("up", 0.02), ("down", 0.03)]
        self.assertEqual(recorder.events(*pressing, ("tick", LONG_S)), ["long"])
        letting_go = [("up", 2.0), ("down", 2.01), ("up", 2.02), ("tick", 3.0)]
        self.assertEqual(
            recorder.events(*letting_go), ["long"], "no short press after the question"
        )
        short = [("down", 5.0), ("up", 5.1), ("down", 5.11), ("up", 5.12), ("tick", 6.0)]
        self.assertEqual(recorder.events(*short), ["long", "short"])

    def test_repeated_and_lonely_reports_are_ignored(self) -> None:
        recorder = Recorder()
        self.assertEqual(recorder.events(("up", 0.0), ("tick", 1.0)), [], "let go without a press")
        held = [("down", 2.0), ("down", 2.5), ("down", 2.9), ("up", 2.95), ("tick", 3.5)]
        self.assertEqual(recorder.events(*held), ["short"], "the start of the press counts")

    def test_quick_presses_are_each_told(self) -> None:
        recorder = Recorder()
        told = recorder.events(("down", 0.0), ("up", 0.1), ("down", 0.2), ("up", 0.3))
        self.assertEqual(told, ["short"], "the first is told when the second begins")
        self.assertEqual(recorder.events(("tick", 0.4)), ["short", "short"])

    def test_wait_says_when_to_look_again(self) -> None:
        judge = Recorder().judge
        self.assertIsNone(judge.wait_s(0.0), "nothing to wait for")
        judge.key(True, 1.0)
        self.assertAlmostEqual(judge.wait_s(1.25) or 0, LONG_S - 0.25)
        judge.tick(1.0 + LONG_S)
        self.assertIsNone(judge.wait_s(2.5), "asked already: until it is let go")
        judge.key(False, 3.0)
        self.assertAlmostEqual(judge.wait_s(3.0) or 0, BOUNCE_S)
        self.assertEqual(judge.wait_s(9.0), 0.0, "overdue: at once")


class PressOnlyTest(unittest.TestCase):
    """A driver that reports only the pressing: every press is short, a double press asks."""

    def test_press_is_short_at_once_and_a_second_soon_after_asks(self) -> None:
        recorder = Recorder(reports_release=False)
        self.assertEqual(recorder.events(("down", 0.0)), ["short"])
        self.assertEqual(recorder.events(("down", DOUBLE_PRESS_S - 0.1)), ["short", "long"])
        third = recorder.events(("down", DOUBLE_PRESS_S + 0.1))
        self.assertEqual(third, ["short", "long", "short"], "a third press counts anew")

    def test_slow_presses_and_bounces(self) -> None:
        recorder = Recorder(reports_release=False)
        steps = [("down", 0.0), ("down", 0.01), ("up", 0.02), ("down", DOUBLE_PRESS_S + 0.1)]
        self.assertEqual(recorder.events(*steps, ("tick", 30.0)), ["short", "short"])
        self.assertIsNone(recorder.judge.wait_s(30.0), "nothing is ever pending")

    def test_bounce_is_shorter_than_a_double_press(self) -> None:
        self.assertLess(button.BOUNCE_S * 4, button.DOUBLE_PRESS_S)
