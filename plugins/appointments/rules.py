"""The days of a repeating event (`RRULE`, RFC 5545 section 3.3.10), as calendar days.

An event keeps its time of day, so a rule only says on which days it takes place. `days` yields
them in order. Not every rule is known (`UnknownRuleError`): repetitions within a day and by the
number of the week do not occur in the calendars of a family, and a guess would show wrong days.
"""

from __future__ import annotations

import calendar
import datetime
import re
from collections.abc import Callable, Iterator
from typing import NamedTuple

from .effort import Effort

Day = datetime.date
ONE_DAY = datetime.timedelta(days=1)
WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
NUMBER = re.compile(r"[+-]?[0-9]{1,6}")
BY_DAY = re.compile(r"([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)")
DAILY, WEEKLY, MONTHLY, YEARLY = "DAILY", "WEEKLY", "MONTHLY", "YEARLY"
KNOWN = {
    "FREQ", "INTERVAL", "COUNT", "UNTIL", "WKST", "BYDAY", "BYMONTHDAY", "BYMONTH", "BYYEARDAY",
    "BYSETPOS",
}  # fmt: skip
# A rule that names days that never come (31 February) ends after this many empty periods.
EMPTY_PERIODS_MAX = 1500
LAST_YEAR = 9998
WEEKS_MAX = 53


class UnknownRuleError(ValueError):
    """The rule cannot be followed. The message says why."""


class Rule(NamedTuple):
    """A repetition, taken apart."""

    frequency: str
    interval: int
    times: int | None  # `COUNT`
    until: str | None  # as written: a day or a moment
    week_start: int
    weekdays: tuple[tuple[int, int], ...]  # (ordinal or 0, weekday)
    month_days: tuple[int, ...]
    months: tuple[int, ...]
    year_days: tuple[int, ...]
    positions: tuple[int, ...]


def parse(text: str) -> Rule:
    """Return the rule of the value of an `RRULE`. Raises UnknownRuleError."""
    parts = dict(part.split("=", 1) for part in text.strip().upper().split(";") if "=" in part)
    unknown = set(parts) - KNOWN
    frequency = parts.get("FREQ", "")
    if unknown or frequency not in (DAILY, WEEKLY, MONTHLY, YEARLY):
        raise UnknownRuleError(f"not followed: {', '.join(sorted(unknown)) or frequency}")
    start = parts.get("WKST", "MO")
    count = _numbers(parts, "COUNT", 1, 100_000)
    interval = _numbers(parts, "INTERVAL", 1, 10_000)
    if start not in WEEKDAYS or len(count) > 1 or len(interval) > 1:
        raise UnknownRuleError("a part of the rule is not valid")
    return Rule(
        frequency=frequency,
        interval=interval[0] if interval else 1,
        times=count[0] if count else None,
        until=parts.get("UNTIL"),
        week_start=WEEKDAYS.index(start),
        weekdays=_weekdays(parts.get("BYDAY", ""), frequency),
        month_days=_numbers(parts, "BYMONTHDAY", -31, 31),
        months=_numbers(parts, "BYMONTH", 1, 12),
        year_days=_numbers(parts, "BYYEARDAY", -366, 366),
        positions=_numbers(parts, "BYSETPOS", -366, 366),
    )


def _numbers(parts: dict[str, str], name: str, least: int, most: int) -> tuple[int, ...]:
    if name not in parts:
        return ()
    entries = dict.fromkeys(entry.strip() for entry in parts[name].split(","))
    if not all(NUMBER.fullmatch(entry) for entry in entries):
        raise UnknownRuleError(f"{name} is no number")
    numbers = tuple(int(entry) for entry in entries)
    if any(number == 0 or not least <= number <= most for number in numbers):
        raise UnknownRuleError(f"{name} is out of range")
    return numbers


def _weekdays(text: str, frequency: str) -> tuple[tuple[int, int], ...]:
    found = []
    for entry in dict.fromkeys(text.split(",")) if text else ():
        match = BY_DAY.fullmatch(entry.strip())
        if match is None:
            raise UnknownRuleError("BYDAY is not valid")
        ordinal = int(match[1] or 0)
        if abs(ordinal) > WEEKS_MAX:
            raise UnknownRuleError("no year has so many weeks")
        if ordinal and frequency not in (MONTHLY, YEARLY):
            raise UnknownRuleError("a numbered weekday needs a month or a year")
        found.append((ordinal, WEEKDAYS.index(match[2])))
    return tuple(found)


def days(rule: Rule, start: Day, near: Day, effort: Effort | None = None) -> Iterator[Day]:
    """Yield the days of an event that begins on `start`, in order, `start` itself first.

    Days long before `near` may be left out: without `count` nobody needs them. `until` is not
    looked at, it depends on the time of day (events.py). `effort` is asked at every period: many
    may pass without a day.
    """
    period = 0 if rule.times else max(0, _periods_between(rule, start, near) - 1)
    left, empty = rule.times, 0
    if period == 0:
        yield start  # the first day belongs to the event, whether it fits the rule or not
        left = left - 1 if left else None
    while empty < EMPTY_PERIODS_MAX and left != 0:
        if effort is not None:
            effort.check()
        span = _span(rule, start, period)
        if span is None:
            return
        found = [day for day in _chosen(rule, start, span) if day > start]
        empty = 0 if found else empty + 1
        yield from found[:left]
        left = None if left is None else max(0, left - len(found))
        period += 1


def _week_of(day: Day, week_start: int) -> Day:
    return day - datetime.timedelta(days=(day.weekday() - week_start) % 7)


def _periods_between(rule: Rule, start: Day, near: Day) -> int:
    """Return how many periods lie between two days, 0 if `near` comes first."""
    if near <= start:
        return 0
    if rule.frequency == DAILY:
        units = (near - start).days
    elif rule.frequency == WEEKLY:
        units = (near - _week_of(start, rule.week_start)).days // 7
    else:
        months = (near.year - start.year) * 12 + near.month - start.month
        units = months if rule.frequency == MONTHLY else near.year - start.year
    return units // rule.interval


def _span(rule: Rule, start: Day, period: int) -> tuple[Day, Day] | None:
    """Return the first and the last day of a period, None beyond the end of the calendar."""
    steps = period * rule.interval
    if rule.frequency in (DAILY, WEEKLY):
        weekly = rule.frequency == WEEKLY
        base = _week_of(start, rule.week_start) if weekly else start
        try:
            first = base + datetime.timedelta(days=steps * (7 if weekly else 1))
            return first, first + datetime.timedelta(days=6 if weekly else 0)
        except OverflowError:
            return None
    month = start.month - 1 + steps if rule.frequency == MONTHLY else 0
    year = start.year + (month // 12 if rule.frequency == MONTHLY else steps)
    if year > LAST_YEAR:
        return None
    if rule.frequency == YEARLY:
        return Day(year, 1, 1), Day(year, 12, 31)
    month = month % 12 + 1
    return Day(year, month, 1), Day(year, month, calendar.monthrange(year, month)[1])


def _chosen(rule: Rule, start: Day, span: tuple[Day, Day]) -> list[Day]:
    """Return the days of one period the rule names, in order."""
    fits = _fitting(rule, start)
    found = [day for day in _candidates(rule, start, span) if fits(day)]
    if not rule.positions:
        return found
    size = len(found)
    places = {place - 1 if place > 0 else size + place for place in rule.positions}
    return [found[place] for place in sorted(places) if 0 <= place < size]


def _plain(rule: Rule) -> bool:
    """Tell whether the rule names no day itself: then it repeats the one of the start."""
    return not (rule.weekdays or rule.month_days or rule.year_days)


def _candidates(rule: Rule, start: Day, span: tuple[Day, Day]) -> Iterator[Day]:
    """Yield the days of a period, of a year only the months that count."""
    first, last = span
    months = rule.months
    if rule.frequency == YEARLY and _plain(rule):
        months = months or (start.month,)
    if rule.frequency != YEARLY or not months:
        for offset in range((last - first).days + 1):
            yield first + datetime.timedelta(days=offset)
        return
    for month in sorted(set(months)):
        for number in range(1, calendar.monthrange(first.year, month)[1] + 1):
            yield Day(first.year, month, number)


def _fitting(rule: Rule, start: Day) -> Callable[[Day], bool]:
    """Return the test whether a day fits what the rule names."""
    month_days = rule.month_days
    weekdays = rule.weekdays
    if _plain(rule):
        if rule.frequency in (MONTHLY, YEARLY):
            month_days = (start.day,)
        elif rule.frequency == WEEKLY:
            weekdays = ((0, start.weekday()),)
    in_year = rule.frequency == YEARLY and not rule.months

    def fits(day: Day) -> bool:
        if rule.months and day.month not in rule.months:
            return False
        if month_days and not _numbered(day.day, _length(day, False), month_days):
            return False
        number = day.timetuple().tm_yday
        if rule.year_days and not _numbered(number, _length(day, True), rule.year_days):
            return False
        return not weekdays or _is_weekday(day, weekdays, in_year)

    return fits


def _length(day: Day, of_year: bool) -> int:
    if of_year:
        return 366 if calendar.isleap(day.year) else 365
    return calendar.monthrange(day.year, day.month)[1]


def _numbered(number: int, length: int, wanted: tuple[int, ...]) -> bool:
    """Tell whether a day is one of the numbers, which count from the end where negative."""
    return number in wanted or number - length - 1 in wanted


def _is_weekday(day: Day, wanted: tuple[tuple[int, int], ...], in_year: bool) -> bool:
    number = day.timetuple().tm_yday if in_year else day.day
    length = _length(day, in_year)
    forward, backward = (number - 1) // 7 + 1, -((length - number) // 7 + 1)
    return any(
        day.weekday() == weekday and ordinal in (0, forward, backward)
        for ordinal, weekday in wanted
    )
