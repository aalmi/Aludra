"""Calendar arithmetic of the plugin `countdown`: whole months and years between two days.

One rule covers every day a month lacks: it becomes the first day of the following month. So
the anniversary of 29 February is 1 March in a year without one, and a month after 31 January
is 1 March.
"""

from __future__ import annotations

import datetime

MONTHS_PER_YEAR = 12
DAYS_PER_WEEK = 7


def shifted(start: datetime.date, months: int) -> datetime.date:
    """Return `start` moved on by whole months."""
    year, month = divmod(start.year * MONTHS_PER_YEAR + start.month - 1 + months, MONTHS_PER_YEAR)
    try:
        return datetime.date(year, month + 1, start.day)
    except ValueError:  # the month has no such day
        year, month = divmod(year * MONTHS_PER_YEAR + month + 1, MONTHS_PER_YEAR)
        return datetime.date(year, month + 1, 1)


def whole_months(start: datetime.date, today: datetime.date) -> int:
    """Return how many whole months lie between `start` and a later `today`."""
    months = (today.year - start.year) * MONTHS_PER_YEAR + today.month - start.month
    return months if shifted(start, months) <= today else months - 1


def whole_years(start: datetime.date, today: datetime.date) -> int:
    """Return how many anniversaries of `start` have come up to `today`, that day included."""
    return whole_months(start, today) // MONTHS_PER_YEAR


def anniversary(start: datetime.date, years: int) -> datetime.date:
    """Return the day on which `start` is that many years ago."""
    return shifted(start, years * MONTHS_PER_YEAR)


def next_return(start: datetime.date, today: datetime.date) -> datetime.date:
    """Return when a day that comes every year comes next. Today counts, so does its first time."""
    if start >= today:
        return start
    years = whole_years(start, today)
    this_one = anniversary(start, years)
    return this_one if this_one == today else anniversary(start, years + 1)


def span(start: datetime.date, today: datetime.date) -> dict[str, int]:
    """Return the time from `start` to a later `today`: years, months and days, and whole weeks."""
    months = whole_months(start, today)
    return {
        "years": months // MONTHS_PER_YEAR,
        "months": months % MONTHS_PER_YEAR,
        "days": (today - shifted(start, months)).days,
        "weeks": (today - start).days // DAYS_PER_WEEK,
    }
