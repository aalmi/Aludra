"""Aurora: reading NOAA's forecast and what a Kp means at a place in a night."""

from __future__ import annotations

import unittest
from typing import Any

from frame_kit import astro

from plugins.nightsky import aurora
from plugins.nightsky.tests.support import (
    BERLIN,
    HOBART,
    HOUR_S,
    KP_STEP_S,
    MUNICH,
    ORDINARY,
    QUITO,
    STOCKHOLM,
    SYDNEY,
    TROMSO,
    Place,
    kp_answer,
    night_at,
    recorded,
    sure,
    utc,
)

EVENING = utc(2026, 11, 26, 21)  # the three hours from 22:00 in Berlin
NOON_AFTER = utc(2026, 11, 27, 12)


def judged(place: Place, kp: float, special: dict[int, float] | None = None,
           sensitivity: str = "normal", now: int = ORDINARY) -> dict[str, Any] | None:  # fmt: skip
    """Return the level at a place for a forecast that holds `kp` except where `special` says."""
    night = night_at(place, now)
    rows = aurora.read_rows(kp_answer(now, kp, special))
    return aurora.judged(rows, night, sensitivity, now)


class Reading(unittest.TestCase):
    """The forecast as NOAA sends it, and what is left of a broken one."""

    def test_recorded_answer(self) -> None:
        rows = aurora.read_rows(recorded("kp.json"))
        self.assertEqual(len(rows), 81)
        self.assertEqual(rows[0], (utc(2026, 11, 19), 5.0))
        self.assertEqual(rows[-1], (utc(2026, 11, 29), 2.0))
        self.assertEqual({later[0] - row[0] for row, later in zip(rows, rows[1:])}, {KP_STEP_S})
        self.assertTrue(all(0 <= kp <= 9 for _, kp in rows))

    def test_answers_that_are_no_forecast(self) -> None:
        for answer in (None, {}, [], "kp", 7, [None, 3, "x"], {"time_tag": "2026-11-26T00:00:00"},
                       [["time_tag", "kp"], ["2026-11-26 00:00:00", "3.00"]]):  # fmt: skip
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                aurora.read_rows(answer)

    def test_unusable_steps_are_left_out(self) -> None:
        good = {"time_tag": "2026-11-26T21:00:00", "kp": 4.33}
        broken = [
            {"time_tag": "2026-11-26T18:00:00"},
            {"time_tag": "yesterday", "kp": 3},
            {"time_tag": 1795651200, "kp": 3},
            {"time_tag": "2026-11-26T15:00:00", "kp": "5"},
            {"time_tag": "2026-11-26T12:00:00", "kp": True},
            {"time_tag": "2026-11-26T09:00:00", "kp": 9.5},
            {"time_tag": "2026-11-26T06:00:00", "kp": -1},
            {"time_tag": "2026-11-26T03:00:00", "kp": float("nan")},
            {"time_tag": "2026-13-41T03:00:00", "kp": 2},
        ]
        self.assertEqual(aurora.read_rows([*broken, good]), [(EVENING, 4.33)])

    def test_steps_are_sorted_and_a_repeated_one_counts_once(self) -> None:
        answer = [
            {"time_tag": "2026-11-27T00:00:00", "kp": 3},
            {"time_tag": "2026-11-26T21:00:00", "kp": 4},
            {"time_tag": "2026-11-27T00:00:00Z", "kp": 5},
        ]
        self.assertEqual(aurora.read_rows(answer), [(EVENING, 4.0), (EVENING + KP_STEP_S, 5.0)])

    def test_steps_of_an_earlier_data_are_checked_like_foreign_ones(self) -> None:
        previous = {"aurora": {"kp": [[EVENING + KP_STEP_S, 3], [EVENING, 4.5], [EVENING, "5"],
                                      ["x", 2], [EVENING, 12], [1], None, [True, 2]]}}  # fmt: skip
        self.assertEqual(aurora.kept_rows(previous), [(EVENING, 4.5), (EVENING + KP_STEP_S, 3.0)])
        nothings: list[Any] = [None, {}, {"aurora": None}, {"aurora": {"kp": "x"}}, []]
        for nothing in nothings:
            self.assertEqual(aurora.kept_rows(nothing), [])


class Thresholds(unittest.TestCase):
    """The Kp a place needs, by its magnetic latitude."""

    def test_kp_needed_by_latitude(self) -> None:
        # (possible from, likely from), read off the rule: edge of the ring at 66 - 2 Kp degrees.
        for place, possible, likely in (
            (TROMSO, -1.7, -0.7),
            (STOCKHOLM, 3.0, 4.0),
            (BERLIN, 5.9, 6.9),
            (MUNICH, 7.9, 8.9),
            (HOBART, 7.2, 8.2),
            (SYDNEY, 11.9, 12.9),
            (QUITO, 27.5, 28.5),
        ):
            with self.subTest(place["name"]):
                found = aurora.needed_kp(place["lat"], place["lon"], "normal")
                self.assertAlmostEqual(found[0], possible, delta=0.06)
                self.assertAlmostEqual(found[1], likely, delta=0.06)

    def test_rule_of_the_ring(self) -> None:
        magnetic = astro.geomagnetic_latitude_deg(BERLIN["lat"], BERLIN["lon"])
        possible, likely = aurora.needed_kp(BERLIN["lat"], BERLIN["lon"], "normal")
        self.assertAlmostEqual(66 - 2 * likely, magnetic, delta=1e-9)
        self.assertAlmostEqual(66 - 2 * possible, magnetic + 2, delta=1e-9)

    def test_sensitivity_shifts_by_one_step_of_kp(self) -> None:
        normal = aurora.needed_kp(BERLIN["lat"], BERLIN["lon"], "normal")
        cautious = aurora.needed_kp(BERLIN["lat"], BERLIN["lon"], "cautious")
        early = aurora.needed_kp(BERLIN["lat"], BERLIN["lon"], "early")
        self.assertEqual(cautious, (normal[0] + 1, normal[1] + 1))
        self.assertEqual(early, (normal[0] - 1, normal[1] - 1))
        self.assertEqual(aurora.needed_kp(BERLIN["lat"], BERLIN["lon"], "whatever"), normal)


class Judging(unittest.TestCase):
    """The level for the dark hours of a night."""

    def test_levels_in_berlin(self) -> None:
        for kp, level in ((2, "unlikely"), (5.67, "unlikely"), (6, "possible"), (6.67, "possible"),
                          (7, "likely"), (9, "likely")):  # fmt: skip
            with self.subTest(kp=kp):
                found = sure(judged(BERLIN, 2, {EVENING: kp}))
                self.assertEqual((found["level"], found["kp_max"]), (level, kp))

    def test_levels_follow_the_sensitivity(self) -> None:
        for sensitivity, kp, level in (
            ("early", 5, "possible"), ("early", 6, "likely"), ("normal", 5, "unlikely"),
            ("cautious", 6, "unlikely"), ("cautious", 7, "possible"), ("cautious", 8, "likely"),
        ):  # fmt: skip
            with self.subTest(sensitivity=sensitivity, kp=kp):
                found = sure(judged(BERLIN, 2, {EVENING: kp}, sensitivity))
                self.assertEqual(found["level"], level)

    def test_levels_by_latitude(self) -> None:
        for place, kp, level in (
            (TROMSO, 0, "likely"), (STOCKHOLM, 3.33, "possible"), (STOCKHOLM, 4.33, "likely"),
            (MUNICH, 7, "unlikely"), (MUNICH, 8, "possible"), (QUITO, 9, "unlikely"),
        ):  # fmt: skip
            with self.subTest(place["name"], kp=kp):
                self.assertEqual(sure(judged(place, kp))["level"], level)

    def test_fields_of_an_announcement(self) -> None:
        night = night_at(BERLIN, ORDINARY)
        found = sure(judged(BERLIN, 2, {EVENING: 6.33, EVENING + KP_STEP_S: 7}))
        self.assertEqual(found["level"], "likely")
        self.assertEqual((found["possible_kp"], found["likely_kp"]), (5.9, 6.9))
        self.assertEqual(found["magnetic_latitude"], 52.2)
        self.assertEqual((found["from"], found["until"]), (EVENING, EVENING + 2 * KP_STEP_S))
        self.assertEqual(found["azimuth_deg"], 0)
        self.assertEqual(found["kp"][0][1], 2.0)
        self.assertIn([EVENING, 6.33], found["kp"])
        self.assertTrue(all(begin + KP_STEP_S > night.sunset for begin, _ in found["kp"]))

    def test_time_to_look_is_cut_to_the_darkness(self) -> None:
        found = sure(judged(BERLIN, 7))
        span = sure(aurora.dark_span(night_at(BERLIN, ORDINARY)))
        self.assertEqual((found["from"], found["until"]), span)
        self.assertLess(
            span[0], night_at(BERLIN, ORDINARY).dark_from, "aurora counts from nautical dusk"
        )

    def test_storm_in_daylight_is_no_reason(self) -> None:
        found = sure(judged(BERLIN, 2, {utc(2026, 11, 26, 9): 8, NOON_AFTER - KP_STEP_S: 8}))
        self.assertEqual(found["level"], "unlikely")
        self.assertEqual((found["from"], found["until"]), (None, None))
        self.assertEqual(found["kp_max"], 2.0)

    def test_what_is_over_does_not_count(self) -> None:
        small_hours = utc(2026, 11, 27, 3, 30)
        found = sure(judged(BERLIN, 2, {EVENING: 8}, now=small_hours))
        self.assertEqual(found["level"], "unlikely")
        still = sure(judged(BERLIN, 2, {EVENING: 8}, now=EVENING + 2 * HOUR_S))
        self.assertEqual(still["level"], "likely")

    def test_southern_hemisphere_looks_south(self) -> None:
        found = sure(judged(HOBART, 8, now=utc(2026, 11, 26, 3)))
        self.assertEqual((found["level"], found["azimuth_deg"]), ("possible", 180))
        self.assertLess(found["magnetic_latitude"], -45)

    def test_direction_to_the_ring(self) -> None:
        # Berlin lies equatorward of the ring, Longyearbyen (about 75 degrees magnetic) poleward.
        self.assertEqual(aurora.towards(52.2, 7), aurora.NORTH_DEG)
        self.assertEqual(aurora.towards(75.0, 2), aurora.SOUTH_DEG, "over the polar cap")
        self.assertEqual(aurora.towards(67.0, 2), aurora.NORTH_DEG, "in the ring")
        self.assertEqual(aurora.towards(-75.0, 2), aurora.NORTH_DEG, "the same in the south")
        self.assertEqual(aurora.towards(-50.0, 8), aurora.SOUTH_DEG)
        edge = aurora.EDGE_AT_KP_0_DEG - aurora.EDGE_DEG_PER_KP * 3 + aurora.OVAL_WIDTH_DEG
        self.assertEqual(aurora.towards(edge, 3), aurora.NORTH_DEG, "the far edge of the ring")
        self.assertEqual(aurora.towards(edge + 0.1, 3), aurora.SOUTH_DEG)

    def test_forecast_that_does_not_reach_the_night_gives_nothing(self) -> None:
        night = night_at(BERLIN, ORDINARY)
        old = aurora.read_rows(kp_answer(ORDINARY - 10 * 24 * HOUR_S, 8))
        self.assertIsNone(aurora.judged(old, night, "normal", ORDINARY))
        self.assertIsNone(aurora.judged([], night, "normal", ORDINARY))


if __name__ == "__main__":
    unittest.main()
