"""The checks of the kit for what a data part works from: the place, the age of a part."""

from __future__ import annotations

import unittest

from frame_kit import inputs


class Place(unittest.TestCase):
    """A place is an object with latitude and longitude in range. Anything else is none."""

    def test_usable_place(self) -> None:
        found = inputs.place({"name": "Musterstadt", "lat": 52, "lon": -13.5})
        self.assertEqual(found, {"lat": 52.0, "lon": -13.5})
        self.assertIsInstance(found and found["lat"], float)
        self.assertEqual(inputs.place({"lat": -90, "lon": 180}), {"lat": -90.0, "lon": 180.0})

    def test_no_usable_place(self) -> None:
        for value in (
            None,
            "Berlin",
            [52, 13],
            {"lat": 52},
            {"lat": 91, "lon": 0},
            {"lat": 0, "lon": -180.5},
            {"lat": True, "lon": 0},
            {"lat": "52", "lon": "13"},
            {"lat": float("nan"), "lon": 0},
        ):
            self.assertIsNone(inputs.place(value), value)


class Number(unittest.TestCase):
    """A number of an answer is a finite int or float within its bounds. Anything else is none."""

    def test_usable_numbers_become_floats(self) -> None:
        self.assertEqual(inputs.number(3), 3.0)
        self.assertIsInstance(inputs.number(3), float)
        self.assertEqual(inputs.number(-1.5, -2, 0), -1.5)
        self.assertEqual(inputs.number(0, 0, 0), 0.0)

    def test_no_usable_number(self) -> None:
        huge = 10**400  # JSON allows it, a float cannot hold it
        for value in (None, "3", True, [1], float("nan"), float("inf"), huge, -huge):
            self.assertIsNone(inputs.number(value), value)
        self.assertIsNone(inputs.number(5, 0, 4))
        self.assertIsNone(inputs.number(-0.1, 0))


class Due(unittest.TestCase):
    """A part is due when it was never fetched, is old enough or comes from the future."""

    def test_never_fetched(self) -> None:
        for fetched in (None, "1000", True, [1]):
            self.assertTrue(inputs.is_due(fetched, 1000, 300), fetched)

    def test_due_a_minute_before_the_interval(self) -> None:
        self.assertFalse(inputs.is_due(1000, 1000 + 239, 300))
        self.assertTrue(inputs.is_due(1000, 1000 + 240, 300))
        self.assertFalse(inputs.is_due(1000, 1000 + 299, 300, margin_s=0))

    def test_time_from_the_future_counts_as_due(self) -> None:
        self.assertTrue(inputs.is_due(2000, 1999, 300))
