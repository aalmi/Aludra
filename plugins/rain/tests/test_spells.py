"""The spells of rain within the bars of an hour: begin, end, strength, and their limits."""

from __future__ import annotations

import unittest
from typing import Any

from plugins.rain import spells

START = 1_795_599_900


def bars(rates: list[float], step_s: int = 300) -> list[dict[str, Any]]:
    """Return bars with these rates, one step after the other."""
    return [{"time": START + step_s * place, "mm_h": rate} for place, rate in enumerate(rates)]


def minute(at: int | None) -> int | None:
    """Return a moment as minutes after the first bar began. None stays None."""
    return None if at is None else (at - START) // 60


def found(rates: list[float], step_s: int = 300) -> list[tuple[Any, ...]]:
    """Return the spells as (minute it starts, minute it ends or None, peak)."""
    listed = spells.of_bars(bars(rates, step_s), step_s)
    return [
        (minute(spell["starts"]), minute(spell["ends"]), spell["peak_mm_h"]) for spell in listed
    ]


class Spells(unittest.TestCase):
    """Good cases: dry, a shower, rain that lasts, rain that is ending."""

    def test_dry_hour_has_no_spell(self) -> None:
        self.assertEqual(found([0.0] * 12), [])
        self.assertEqual(found([]), [])

    def test_shower_begins_and_ends_within_the_hour(self) -> None:
        self.assertEqual(found([0, 0, 0, 0.6, 2.4, 1.2, 0, 0, 0, 0, 0, 0]), [(15, 30, 2.4)])

    def test_rain_all_hour_has_no_end(self) -> None:
        self.assertEqual(found([1.2] * 11 + [12.0]), [(0, None, 12.0)])

    def test_rain_that_is_falling_ends_within_the_hour(self) -> None:
        self.assertEqual(found([3.6, 1.2, 0.24, 0, 0, 0, 0, 0, 0, 0, 0, 0]), [(0, 15, 3.6)])

    def test_rain_that_comes_and_stays_has_no_end(self) -> None:
        self.assertEqual(found([0] * 10 + [0.12, 0.12]), [(50, None, 0.12)])
        self.assertEqual(found([0] * 11 + [0.12]), [(55, None, 0.12)])


class Limits(unittest.TestCase):
    """Where rain begins, and when two spells are one."""

    def test_rain_begins_at_a_tenth_of_a_millimetre_an_hour(self) -> None:
        self.assertEqual(found([0.09, 0.1, 0.09]), [(5, 10, 0.1)])

    def test_one_dry_frame_does_not_end_the_rain(self) -> None:
        self.assertEqual(found([1.2, 0, 2.4, 0, 0, 0]), [(0, 15, 2.4)])
        self.assertEqual(
            found([1.2, 0, 0.6, 0, 0.6]), [(0, None, 1.2)], "nor two gaps of one frame"
        )

    def test_two_dry_frames_part_two_showers(self) -> None:
        self.assertEqual(found([1.2, 0, 0, 2.4, 0, 0]), [(0, 5, 1.2), (15, 20, 2.4)])
        self.assertEqual(found([0, 1.2, 0, 0, 0.6, 0.6]), [(5, 10, 1.2), (20, None, 0.6)])

    def test_steps_of_15_minutes_are_never_merged(self) -> None:
        self.assertEqual(found([0.4, 0, 0.8, 0], 900), [(0, 15, 0.4), (30, 45, 0.8)])
        self.assertEqual(found([0, 0, 0, 0.4], 900), [(45, None, 0.4)])
