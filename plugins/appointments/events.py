"""The appointments of a calendar within a span of days.

Every event becomes its occurrences: repeated by its rule and its extra days, without the days
taken out, and with the occurrences that were moved or changed on their own in their new form.
"""

from __future__ import annotations

import datetime
import unicodedata
from collections.abc import Iterable, Iterator
from typing import Any, NamedTuple

from . import moments, rules, zones
from .effort import Effort, TooMuchError
from .lines import Component, Property
from .moments import Length, Moment, UnreadableError, When, day_of, is_day

Event = dict[str, Any]
TITLE_LENGTH, PLACE_LENGTH = 120, 80
CANCELLED = "CANCELLED"
# Signs that break a line become a blank. Signs that are not seen but steer the text (zero
# width, U+202E turns it round) or are no letter are taken out.
BLANKS = ("Cc", "Zl", "Zp")
HIDDEN = ("Cf", "Co", "Cs", "Cn")
# They join and part letters in some scripts, and the parts of an emoji: they are needed.
JOINERS = "\u200c\u200d"
SEQUENCE_DIGITS = 9
MIDNIGHT = datetime.time(0)
# So many days of one rule are gone through at most (every day for 137 years).
DAYS_MAX = 50_000
# Appointments of one calendar within the span.
EVENTS_MAX = 5000
# An unreadable event that began longer ago than this is no loss.
LONG_OVER = datetime.timedelta(days=400)


class Span(NamedTuple):
    """The days that count, both included."""

    first: datetime.date
    last: datetime.date


class Found(NamedTuple):
    """The appointments, and whether some are missing or may stand at a wrong place."""

    events: list[Event]
    partly: bool


class _Changes:
    """The occurrences of one event that were changed on their own."""

    def __init__(self) -> None:
        self.parts: dict[Any, tuple[When, Component]] = {}
        self.ends: list[When] = []  # after these another version holds

    def add(self, when: When, part: Component) -> None:
        known = self.parts.get(_key(when))
        self.parts[_key(when)] = (when, _newer(known[1] if known else None, part))

    def replaced(self, start: When) -> set[Any]:
        """Return what they stand for, as keys of an event that begins like this."""
        return {_named(when, start) for when, _ in self.parts.values()}


class _Reader:
    """Reads one calendar. `partly` is set where something could not be followed."""

    def __init__(self, own: moments.Zones, span: Span, effort: Effort) -> None:
        self.own = own
        self.span = span
        self.effort = effort
        self.partly = False
        self.count = 0

    def events(self, parts: Iterable[Component]) -> Iterator[Event]:
        masters: dict[str, Component] = {}
        changed: dict[str, _Changes] = {}
        for number, part in enumerate(parts):
            self.effort.check()
            identifier = _value(part, "UID") or f"#{number}"
            replaced = part.first("RECURRENCE-ID")
            if replaced is None:
                masters[identifier] = _newer(masters.get(identifier), part)
            else:
                self._change(changed.setdefault(identifier, _Changes()), replaced, part)
        for identifier, part in masters.items():
            changes = changed.get(identifier) or _Changes()
            if _cancelled(part):
                changed.pop(identifier, None)
            else:
                yield from self._readable(part, changes)
        for changes in changed.values():
            for _, part in changes.parts.values():
                yield from self._readable(part, None)

    def _change(self, changes: _Changes, replaced: Property, part: Component) -> None:
        try:
            when = moments.read(replaced, self.own)
            changes.add(when, part)
        except UnreadableError:
            self.partly = True
            return
        if replaced.parameters.get("RANGE", "").upper() == "THISANDFUTURE":
            # How the ones after it changed would be a guess: they are left out.
            self.partly = True
            changes.ends.append(when)

    def _readable(self, part: Component, changes: _Changes | None) -> list[Event]:
        """Return the occurrences of an event, none of one that cannot be read."""
        if _cancelled(part):
            return []
        try:
            return list(self._occurrences(part, changes))
        except (ValueError, OverflowError, OSError):  # unreadable, or beyond the calendar
            self.partly |= not self._long_over(part)
            return []

    def _long_over(self, part: Component) -> bool:
        """Tell whether an unreadable event was once, long ago."""
        day = moments.DAY.match(_value(part, "DTSTART") or "")
        limit = (self.span.first - LONG_OVER).strftime("%Y%m%d")
        repeated = part.first("RRULE") or part.first("RDATE")
        return day is not None and day[0] < limit and repeated is None

    def _occurrences(self, part: Component, changes: _Changes | None) -> Iterator[Event]:
        """Yield the occurrences within the span. `changes` is None for a single changed one."""
        begins = part.first("DTSTART")
        if begins is None:
            raise UnreadableError("an event without a start")
        start = moments.read(begins, self.own)
        length = self._length(part, start)
        starts: Iterable[tuple[When, Length]] = [(start, length)]
        left_out: set[Any] = set()
        if changes is not None:
            starts = self._starts(part, start, length)
            left_out = self._taken_out(part, start) | changes.replaced(start)
        for when, own_length in starts:
            self.effort.check()
            if not left_out.isdisjoint((_key(when), day_of(when))):
                continue
            if changes is not None and any(_after(when, end) for end in changes.ends):
                continue
            left_out.add(_key(when))
            event = self._event(part, when, own_length)
            if event is not None:
                self.count += 1
                if self.count > EVENTS_MAX:
                    raise TooMuchError("too many appointments")
                yield event

    def _length(self, part: Component, start: When) -> Length:
        ends, lasts = part.first("DTEND"), part.first("DURATION")
        if ends is not None:
            return moments.between(start, moments.read(ends, self.own))
        if lasts is not None:
            return moments.duration(lasts.value)
        return Length(1 if is_day(start) else 0, 0)

    def _starts(
        self, part: Component, start: When, length: Length
    ) -> Iterator[tuple[When, Length]]:
        """Yield every start of an event with its length: by the rule and by the extra days."""
        repeated = part.first("RRULE")
        if repeated is None:
            yield start, length
        else:
            for when in self._repeated(repeated, start, length):
                yield when, length
        for line in part.every("RDATE"):
            for entry in line.value.split(","):
                begin, _, end = entry.partition("/")
                when = moments.read(line, self.own, begin)
                own = length
                if end:
                    plain = end.startswith(("P", "+P"))
                    own = (
                        moments.duration(end)
                        if plain
                        else moments.between(when, moments.read(line, self.own, end))
                    )
                yield when, own

    def _repeated(self, line: Property, start: When, length: Length) -> Iterator[When]:
        try:
            rule = rules.parse(line.value)
            until = _until(rule.until, self.own)
        except (rules.UnknownRuleError, UnreadableError):
            self.partly = True
            yield start  # its first day is known, every other one would be a guess
            return
        reach = datetime.timedelta(days=length.days + length.seconds // 86400 + 2)
        near = self.span.first - reach
        for number, day in enumerate(rules.days(rule, day_of(start), near, self.effort)):
            self.effort.check()
            when: When = start.on(day) if isinstance(start, Moment) else day
            # Zones differ by a day at most: past that nothing of this rule is in the span.
            if day > self.span.last + datetime.timedelta(days=1) or _after(when, until):
                return
            if day >= near:
                yield when
            if number > DAYS_MAX:
                self.partly = True
                return

    def _taken_out(self, part: Component, start: When) -> set[Any]:
        """Return what `EXDATE` names. An entry nobody can read does not cost the others."""
        self.partly |= part.first("EXRULE") is not None  # old and rare, not followed
        taken: set[Any] = set()
        for line in part.every("EXDATE"):
            for entry in line.value.split(","):
                self.effort.check()
                try:
                    taken.add(_named(moments.read(line, self.own, entry), start))
                except UnreadableError:
                    self.partly |= entry.strip() != ""
        return taken

    def _event(self, part: Component, start: When, length: Length) -> Event | None:
        """Return an occurrence as `data` carries it, None outside the span."""
        begins: int | None = None
        ends: int | None = None
        if isinstance(start, Moment):
            begins, ends = start.seconds(), moments.shifted(start, length)
            first = datetime.date.fromtimestamp(begins)
            # An event until midnight does not belong to the day that begins then.
            last = datetime.date.fromtimestamp(max(begins, ends - 1))
        else:
            first = start
            last = start + datetime.timedelta(days=max(0, length.days - 1))
        if last < self.span.first or first > self.span.last:
            return None
        return {
            "title": clean(_text(part, "SUMMARY"), TITLE_LENGTH),
            "place": clean(_text(part, "LOCATION"), PLACE_LENGTH),
            "starts": begins,
            "ends": ends,
            "first_day": first.isoformat(),
            "last_day": last.isoformat(),
        }


def _value(part: Component, name: str) -> str | None:
    line = part.first(name)
    return line.value.strip() if line else None


def _text(part: Component, name: str) -> str:
    line = part.first(name)
    return line.text() if line else ""


def clean(text: str, length: int) -> str | None:
    """Return a text as it may be shown on one line, None for an empty one."""
    kept = (
        " " if unicodedata.category(sign) in BLANKS else sign
        for sign in text[: length * 4]
        if sign in JOINERS or unicodedata.category(sign) not in HIDDEN
    )
    return " ".join("".join(kept).split())[:length].strip() or None


def _key(when: When) -> Any:
    """Return what makes two starts the same: the moment, whatever zone it is written in."""
    return when.seconds() if isinstance(when, Moment) else when


def _named(when: When, start: When) -> Any:
    """Return the key of an occurrence that another line names.

    A day alone names the one of that day. A whole day may be named by a moment: some programs
    write midnight, others the moment (UTC) of the midnight at the place.
    """
    if not is_day(start):
        return _key(when)
    if isinstance(when, Moment) and when.zone is moments.UTC and when.wall.time() != MIDNIGHT:
        return datetime.date.fromtimestamp(when.seconds())
    return day_of(when)


def _cancelled(part: Component) -> bool:
    return (_value(part, "STATUS") or "").upper() == CANCELLED


def _newer(one: Component | None, other: Component) -> Component:
    """Return the later version of an event. Of two equal ones the one further down counts."""

    def version(part: Component) -> int:
        text = _value(part, "SEQUENCE") or ""
        return (
            int(text) if text.isascii() and text.isdigit() and len(text) <= SEQUENCE_DIGITS else 0
        )

    return one if one is not None and version(one) > version(other) else other


def _until(text: str | None, own: moments.Zones) -> When | None:
    return None if text is None else moments.read(Property("UNTIL", {}, text), own)


def _after(when: When, until: When | None) -> bool:
    """Tell whether an occurrence lies behind the end of the rule, which itself still counts."""
    if until is None:
        return False
    if isinstance(when, Moment) and isinstance(until, Moment):
        limit = until if until.zone is not None else Moment(until.wall, when.zone)
        return when.seconds() > limit.seconds()
    return day_of(when) > day_of(until)


def read(calendar: Component, span: Span, effort: Effort | None = None) -> Found:
    """Return the appointments of a calendar that touch the span, the earliest first."""
    effort = effort or Effort()
    reader = _Reader(zones.described(calendar, span.first, effort), span, effort)
    found = sorted(reader.events(calendar.parts("VEVENT")), key=order)
    return Found(found, reader.partly)


def order(event: Event) -> tuple[str, int, str]:
    """Return where an appointment stands: by day, whole days first, then by time and title."""
    return (event["first_day"], event["starts"] or 0, event["title"] or "")
