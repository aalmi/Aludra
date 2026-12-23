"""The examples of RFC 5545 (section 3.8.5.3) and what goes beyond them."""

from __future__ import annotations

import datetime
import itertools
import json
import unittest
from pathlib import Path
from typing import Any

from plugins.appointments import rules

Day = datetime.date
# Rule, first day, the days the RFC lists (one text), whether there are more.
EXAMPLES: list[dict[str, Any]] = json.loads(
    Path(__file__).with_name("rule-examples.json").read_text(encoding="utf-8")
)


def listed(years: dict[int, str]) -> list[Day]:
    """Return the days written as in the table."""
    return [
        Day(year, *(int(part) for part in entry.split("/")))
        for year, days in years.items()
        for entry in days.split()
    ]


def found(text: str, start: str, most: int = 60, near: str | None = None) -> list[Day]:
    """Return the first days of a rule."""
    first = Day.fromisoformat(start)
    close = Day.fromisoformat(near) if near else first
    return list(itertools.islice(rules.days(rules.parse(text), first, close), most))


def within(text: str, first: Day, close: Day, window: tuple[Day, Day]) -> list[Day]:
    """Return the days of a rule inside a window, gone through from `close` on."""
    days = itertools.takewhile(
        lambda day: day <= window[1], rules.days(rules.parse(text), first, close)
    )
    return [day for day in days if day >= window[0]]


class ExampleTest(unittest.TestCase):
    """Written by the authors of the standard, not by those of this plugin."""

    def test_every_example(self) -> None:
        self.assertEqual(len(EXAMPLES), 29)
        for example in EXAMPLES:
            with self.subTest(example["rule"]):
                expected = [Day.fromisoformat(day) for day in example["days"].split()]
                days = found(example["rule"], example["start"])
                self.assertEqual(days[: len(expected)], expected)
                self.assertEqual(len(days) > len(expected), example["more"])


class RuleTest(unittest.TestCase):
    """The first day, rules without an end, and rules that are not followed."""

    def test_the_first_day_counts_even_where_it_does_not_fit(self) -> None:
        days = found("FREQ=WEEKLY;BYDAY=WE;COUNT=3", "2026-12-21")
        self.assertEqual(days, listed({2026: "12/21 12/23 12/30"}))

    def test_a_leap_day_comes_only_in_leap_years(self) -> None:
        self.assertEqual(
            [day.year for day in found("FREQ=YEARLY;COUNT=3", "2024-02-29")], [2024, 2028, 2032]
        )

    def test_the_31st_leaves_out_short_months(self) -> None:
        days = found("FREQ=MONTHLY;COUNT=4", "2026-01-31")
        self.assertEqual([day.month for day in days], [1, 3, 5, 7])

    def test_starting_near_gives_the_same_days(self) -> None:
        """An old rule is not gone through from its beginning, and nothing is lost by it."""
        near = Day(2026, 12, 23)
        last = near + datetime.timedelta(days=800)
        for example in EXAMPLES:
            text, first = example["rule"], Day.fromisoformat(example["start"])
            if "COUNT" in text:
                continue
            with self.subTest(text):
                whole = within(text, first, first, (near, last))
                self.assertEqual(within(text, first, near, (near, last)), whole)
                self.assertTrue(whole or "INTERVAL=4" in text)

    def test_a_day_that_never_comes_ends_by_itself(self) -> None:
        self.assertEqual(
            found("FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30", "2026-01-05"), [Day(2026, 1, 5)]
        )
        self.assertEqual(
            len(found("FREQ=YEARLY;INTERVAL=1000", "2026-01-05", 99)), 8, "to year 9998"
        )

    def test_what_is_not_followed(self) -> None:
        for text in (
            "FREQ=HOURLY", "FREQ=YEARLY;BYWEEKNO=20", "FREQ=DAILY;BYHOUR=9,10", "", "COUNT=3",
            "FREQ=DAILY;INTERVAL=0", "FREQ=DAILY;COUNT=x", "FREQ=WEEKLY;BYDAY=1MO",
            "FREQ=MONTHLY;BYDAY=XX", "FREQ=MONTHLY;BYMONTHDAY=32", "FREQ=DAILY;WKST=XX",
        ):  # fmt: skip
            with self.assertRaises(rules.UnknownRuleError, msg=text):
                rules.parse(text)


if __name__ == "__main__":
    unittest.main()
