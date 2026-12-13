"""What the plugin `countdown` calls a round number, and when an entry reaches the next one.

Kept short on purpose (README.md, "Round numbers"): a card that reports something every few
weeks is no longer listened to.
"""

from __future__ import annotations

import datetime
from typing import Any

from . import spans

# Days since a date: 100 and 500, then every full thousand.
EARLY_DAY_MARKS = (100, 500)
DAY_MARK_STEP = 1000
# Full years of an entry that is not marked every year: the first, then every fifth.
FIRST_YEAR = 1
YEAR_MARK_STEP = 5

Mark = dict[str, Any]


def is_day_mark(days: int) -> bool:
    """Tell whether so many days since a date are a round number."""
    return days in EARLY_DAY_MARKS or (days > 0 and days % DAY_MARK_STEP == 0)


def next_day_mark(days: int) -> int:
    """Return the first round number of days above `days`."""
    for mark in EARLY_DAY_MARKS:
        if mark > days:
            return mark
    return (days // DAY_MARK_STEP + 1) * DAY_MARK_STEP


def is_year_mark(years: int, yearly: bool) -> bool:
    """Tell whether so many full years count: each if `yearly`, else the 1st, 5th, 10th, 15th."""
    return years >= FIRST_YEAR and (yearly or years == FIRST_YEAR or years % YEAR_MARK_STEP == 0)


def next_year_mark(years: int, yearly: bool) -> int:
    """Return the first number of full years above `years` that counts."""
    if yearly or years < FIRST_YEAR:
        return years + 1
    return (years // YEAR_MARK_STEP + 1) * YEAR_MARK_STEP


def reached(
    start: datetime.date, today: datetime.date, yearly: bool, round_numbers: bool
) -> Mark | None:
    """Return the mark an entry counting since `start` reaches today, None on a plain day.

    An anniversary goes before a round number of days, should both ever fall on one day.
    """
    years = spans.whole_years(start, today)
    on_anniversary = spans.anniversary(start, years) == today
    if on_anniversary and is_year_mark(years, yearly) and (yearly or round_numbers):
        return {"unit": "years", "value": years}
    days = (today - start).days
    return {"unit": "days", "value": days} if round_numbers and is_day_mark(days) else None


def coming(
    start: datetime.date, today: datetime.date, yearly: bool, round_numbers: bool
) -> list[Mark]:
    """Return the next marks of an entry counting since `start`, each with its day.

    The anniversaries of an entry marked every year are always among them. Round numbers of
    days and of years only if the user wants them (`round_numbers`).
    """
    found = []
    if round_numbers:
        value = next_day_mark((today - start).days)
        found.append(_mark("days", value, start + datetime.timedelta(days=value), today))
    if yearly or round_numbers:
        value = next_year_mark(spans.whole_years(start, today), yearly)
        found.append(_mark("years", value, spans.anniversary(start, value), today))
    return found


def _mark(unit: str, value: int, day: datetime.date, today: datetime.date) -> Mark:
    return {"unit": unit, "value": value, "date": day.isoformat(), "in_days": (day - today).days}
