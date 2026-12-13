"""Round numbers of the countdown plugin: which there are, when they come, the switch for them."""

from __future__ import annotations

import datetime
import unittest
from typing import Any

from plugins.countdown import entries, marks, spans

TODAY = datetime.date(2026, 11, 25)


def day(text: str) -> datetime.date:
    """Return the day written as `YYYY-MM-DD`."""
    return datetime.date.fromisoformat(text)


def before(days: int) -> datetime.date:
    """Return the day that many days before the day of the tests."""
    return TODAY - datetime.timedelta(days=days)


class RoundNumbers(unittest.TestCase):
    """What counts as round is a short list."""

    def test_days_since_a_date(self) -> None:
        round_ones = [n for n in range(1, 12001) if marks.is_day_mark(n)]
        thousands = [1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000, 11000, 12000]
        self.assertEqual(round_ones, [100, 500, *thousands])
        steps = {0: 100, 99: 100, 100: 500, 499: 500, 500: 1000, 999: 1000, 1000: 2000, 9999: 10000}
        for days, following in steps.items():
            self.assertEqual(marks.next_day_mark(days), following, days)
        self.assertFalse(marks.is_day_mark(0))

    def test_full_years(self) -> None:
        every = [years for years in range(31) if marks.is_year_mark(years, yearly=True)]
        self.assertEqual(every, list(range(1, 31)))
        some = [years for years in range(31) if marks.is_year_mark(years, yearly=False)]
        self.assertEqual(some, [1, 5, 10, 15, 20, 25, 30])
        for years, following in {0: 1, 1: 5, 4: 5, 5: 10, 12: 15}.items():
            self.assertEqual(marks.next_year_mark(years, yearly=False), following, years)
        self.assertEqual(marks.next_year_mark(12, yearly=True), 13)

    def test_every_kind_of_mark_is_reached_on_its_day(self) -> None:
        for days in (100, 500, 1000, 5000, 10000):
            reached = marks.reached(before(days), TODAY, yearly=False, round_numbers=True)
            self.assertEqual(reached, {"unit": "days", "value": days})
        for days in (99, 101, 200, 366, 700, 777, 1111, 1500):
            self.assertIsNone(marks.reached(before(days), TODAY, False, True), days)
        third = marks.reached(day("2023-11-25"), TODAY, yearly=True, round_numbers=True)
        self.assertEqual(third, {"unit": "years", "value": 3})
        self.assertIsNone(marks.reached(day("2023-11-25"), TODAY, False, True), "no round year")
        fifth = marks.reached(day("2021-11-25"), TODAY, yearly=False, round_numbers=True)
        self.assertEqual(fifth, {"unit": "years", "value": 5})
        self.assertIsNone(marks.reached(TODAY, TODAY, True, True), "the day itself is no mark")

    def test_the_switch_leaves_only_the_anniversaries_the_user_asked_for(self) -> None:
        self.assertIsNone(marks.reached(before(1000), TODAY, True, round_numbers=False))
        self.assertIsNone(marks.reached(day("2021-11-25"), TODAY, False, round_numbers=False))
        asked_for = marks.reached(day("2023-11-25"), TODAY, yearly=True, round_numbers=False)
        self.assertEqual(asked_for, {"unit": "years", "value": 3})
        start = day("2024-03-01")
        self.assertEqual(marks.coming(start, TODAY, yearly=False, round_numbers=False), [])
        only = marks.coming(start, TODAY, yearly=True, round_numbers=False)
        self.assertEqual([(mark["unit"], mark["value"]) for mark in only], [("years", 3)])

    def test_marks_to_come_carry_their_day(self) -> None:
        found = marks.coming(day("2024-03-01"), TODAY, yearly=False, round_numbers=True)
        thousand = {"unit": "days", "value": 1000, "date": "2026-11-26", "in_days": 1}
        fifth = {"unit": "years", "value": 5, "date": "2029-03-01", "in_days": 827}
        self.assertEqual(found, [thousand, fifth])
        on_the_day = marks.coming(day("2024-03-01"), day("2026-11-26"), False, True)
        self.assertEqual(on_the_day[0]["value"], 2000, "today's mark is not the next one")


class InTheEntries(unittest.TestCase):
    """An entry carries the mark it reaches today. A countdown has none."""

    def counted(self, round_numbers: bool = True, **item: Any) -> entries.Entry:
        usual = {"name": "x", "kind": entries.SINCE, "yearly": False, **item}
        listed, _ = entries.counted([entries.Item(**usual)], TODAY, round_numbers)
        return listed[0]

    def test_marks_of_today(self) -> None:
        self.assertEqual(self.counted(date=before(1000))["mark"], {"unit": "days", "value": 1000})
        ahead = TODAY + datetime.timedelta(days=100)
        left = self.counted(date=ahead, kind=entries.UNTIL)
        self.assertIsNone(left["mark"], "a countdown has no marks")
        self.assertEqual((left["state"], left["days"]), ("until", 100))
        self.assertIsNone(self.counted(False, date=ahead, kind=entries.UNTIL)["mark"])
        self.assertIsNone(self.counted(False, date=before(1000))["mark"])

    def test_seven_thousand_days_are_a_thousand_weeks(self) -> None:
        entry = self.counted(date=before(7000))
        self.assertEqual(entry["mark"], {"unit": "days", "value": 7000})
        self.assertEqual(entry["span"]["weeks"], 1000)


class Spans(unittest.TestCase):
    """Years, months and days between two days."""

    def test_a_day_the_month_lacks_becomes_the_first_of_the_next(self) -> None:
        self.assertEqual(spans.shifted(day("2026-01-31"), 1), day("2026-03-01"))
        self.assertEqual(spans.shifted(day("2026-01-31"), 2), day("2026-03-31"))
        self.assertEqual(spans.shifted(day("2026-12-31"), 2), day("2027-03-01"))
        self.assertEqual(spans.shifted(day("2026-11-30"), 1), day("2026-12-30"))
        self.assertEqual(spans.anniversary(day("2024-02-29"), 4), day("2028-02-29"))
        self.assertEqual(spans.anniversary(day("2024-02-29"), 1), day("2025-03-01"))

    def test_span(self) -> None:
        cases = {
            ("2024-03-01", "2026-11-25"): (2, 8, 24, 142),
            ("2026-11-24", "2026-11-25"): (0, 0, 1, 0),
            ("2026-01-31", "2026-02-28"): (0, 0, 28, 4),
            ("2026-01-31", "2026-03-01"): (0, 1, 0, 4),
            ("2025-11-25", "2026-11-25"): (1, 0, 0, 52),
            ("2025-11-26", "2026-11-25"): (0, 11, 30, 52),
            ("1900-01-01", "2026-11-25"): (126, 10, 24, 6621),
        }
        for (start, today), expected in cases.items():
            found = spans.span(day(start), day(today))
            parts = (found["years"], found["months"], found["days"], found["weeks"])
            self.assertEqual(parts, expected, start)

    def test_next_return_of_a_day(self) -> None:
        self.assertEqual(spans.next_return(day("2020-11-25"), TODAY), TODAY)
        self.assertEqual(spans.next_return(day("2020-11-24"), TODAY), day("2027-11-24"))
        self.assertEqual(spans.next_return(day("2020-11-26"), TODAY), day("2026-11-26"))
        self.assertEqual(spans.next_return(day("2030-01-01"), TODAY), day("2030-01-01"))
