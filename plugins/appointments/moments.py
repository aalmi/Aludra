"""Days and moments as a calendar file writes them, and how long an event takes."""

from __future__ import annotations

import datetime
import re
from typing import NamedTuple, Union

from . import zones
from .lines import Property

DAY = re.compile(r"(\d{4})(\d{2})(\d{2})")
MOMENT = re.compile(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(Z?)")
DURATION = re.compile(
    r"([+-]?)P(?:(\d{1,4})W)?(?:(\d{1,5})D)?(?:T(?:(\d{1,5})H)?(?:(\d{1,6})M)?(?:(\d{1,7})S)?)?"
)
UTC = datetime.timezone.utc
Zones = dict[str, datetime.tzinfo]


class UnreadableError(ValueError):
    """A day or a moment cannot be read."""


class Moment(NamedTuple):
    """A time of day in its zone. Without a zone it is the time of the frame."""

    wall: datetime.datetime
    zone: datetime.tzinfo | None

    def on(self, day: datetime.date) -> Moment:
        """Return the same time of day on another day."""
        return Moment(datetime.datetime.combine(day, self.wall.time()), self.zone)

    def seconds(self) -> int:
        """Return the moment in seconds since 1970.

        A time that a change to summer time skips counts with the offset before the change.
        """
        try:
            return int(self.wall.replace(tzinfo=self.zone).timestamp())
        except (OverflowError, ValueError, OSError) as error:
            raise UnreadableError("the moment is out of range") from error


When = Union[datetime.date, Moment]


def is_day(when: When) -> bool:
    """Tell whether it is a whole day without a time."""
    return not isinstance(when, Moment)


def day_of(when: When) -> datetime.date:
    """Return the day, for a moment the one in its own zone."""
    return when.wall.date() if isinstance(when, Moment) else when


def read(line: Property, own: Zones, text: str | None = None) -> When:
    """Return the day or moment of a line, or of one entry (`text`) of it."""
    value = (line.value if text is None else text).strip()
    try:
        if match := DAY.fullmatch(value):
            return datetime.date(*map(int, match.groups()))
        if match := MOMENT.fullmatch(value):
            numbers = [int(part) for part in match.groups()[:6]]
            numbers[5] = min(numbers[5], 59)  # a leap second
            wall = datetime.datetime(*numbers)  # type: ignore[arg-type]
            if match[7]:
                return Moment(wall, UTC)
            name = line.parameters.get("TZID")
            zone = zones.zone(name, own) if name else None
            if name and zone is None:
                raise UnreadableError("nobody knows the time zone")
            return Moment(wall, zone)
    except ValueError as error:
        raise UnreadableError("no such day or time") from error
    raise UnreadableError("neither a day nor a moment")


class Length(NamedTuple):
    """How long an event takes: whole days on the calendar and seconds."""

    days: int
    seconds: int


def duration(text: str) -> Length:
    """Return the length of a `DURATION`."""
    match = DURATION.fullmatch(text.strip())
    if match is None or match[1] == "-" or not any(match.groups()[1:]):
        raise UnreadableError("no duration")
    weeks, days, hours, minutes, seconds = (int(part or 0) for part in match.groups()[1:])
    return Length(weeks * 7 + days, hours * 3600 + minutes * 60 + seconds)


def between(start: When, end: When) -> Length:
    """Return the length from start to end, none if the end does not fit."""
    if isinstance(start, Moment) and isinstance(end, Moment):
        return Length(0, max(0, end.seconds() - start.seconds()))
    if is_day(start) and is_day(end):
        return Length(max(0, (day_of(end) - day_of(start)).days), 0)
    return Length(0, 0)


def shifted(start: Moment, length: Length) -> int:
    """Return the end of an event in seconds since 1970."""
    try:
        day = start.wall.date() + datetime.timedelta(days=length.days)
    except OverflowError as error:
        raise UnreadableError("the end is out of range") from error
    return start.on(day).seconds() + length.seconds
