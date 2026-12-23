"""The time zones of a calendar file: by their name, else by the rules the file brings.

Most files name a zone of the IANA list (`Europe/Berlin`). Others use names of their own
(`W. Europe Standard Time`) and describe the zone in a `VTIMEZONE`: from which day on which
offset holds. That description is followed then.
"""

from __future__ import annotations

import datetime
import re
import zoneinfo
from bisect import bisect_right
from typing import Any

from . import rules
from .effort import Effort
from .lines import Component

LOCAL_MOMENT = re.compile(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z?")
OFFSET = re.compile(r"([+-])(\d{2})(\d{2})(\d{2})?")
# Some programs write the zone with a prefix: /freeassociation.sourceforge.net/Europe/Berlin.
PREFIXED_PARTS = (3, 2)  # America/Argentina/Buenos_Aires, Europe/Berlin
ZERO = datetime.timedelta(0)
# The changes of an own zone are worked out up to this many years after the present one.
YEARS_AHEAD = 3
# Many files describe a zone since 1601. What was that long ago is on no frame any more.
YEARS_BACK = 30


class DescribedZone(datetime.tzinfo):
    """A zone as a `VTIMEZONE` describes it: the moments (local time) a new offset begins."""

    def __init__(self, name: str, changes: list[tuple[datetime.datetime, Any, Any]]) -> None:
        """Take the changes `(local time, offset before, offset from then on)`, in any order."""
        self._name = name
        self._changes = sorted(changes)
        self._starts = [change[0] for change in self._changes]

    def utcoffset(self, moment: datetime.datetime | None) -> datetime.timedelta:
        """Return the offset at a local time. Before the first change its offset before."""
        if moment is None:
            return ZERO
        wall = moment.replace(tzinfo=None)
        place = bisect_right(self._starts, wall)
        begin, before, after = self._changes[max(0, place - 1)]
        # An hour the change skips counts with the offset before it, as in the zones of Python.
        offset: datetime.timedelta = before if not place or wall - begin < after - before else after
        return offset

    def dst(self, _moment: datetime.datetime | None) -> datetime.timedelta:
        """Return no difference: the file does not have to say, and nobody asks."""
        return ZERO

    def tzname(self, _moment: datetime.datetime | None) -> str:
        """Return the name of the file."""
        return self._name


def _offset(text: str) -> datetime.timedelta | None:
    match = OFFSET.fullmatch(text.strip())
    if match is None:
        return None
    seconds = int(match[2]) * 3600 + int(match[3]) * 60 + int(match[4] or 0)
    offset = datetime.timedelta(seconds=-seconds if match[1] == "-" else seconds)
    return offset if abs(offset) < datetime.timedelta(days=1) else None


def _local(text: str) -> datetime.datetime | None:
    match = LOCAL_MOMENT.fullmatch(text.strip())
    try:
        return datetime.datetime(*(int(part) for part in match.groups())) if match else None  # type: ignore[arg-type]
    except ValueError:
        return None


def _changes(
    part: Component, today: datetime.date, effort: Effort
) -> list[tuple[datetime.datetime, Any, Any]]:
    """Return the changes of one `STANDARD` or `DAYLIGHT`."""
    named = [part.first(name) for name in ("DTSTART", "TZOFFSETFROM", "TZOFFSETTO")]
    if None in named:
        return []
    begin = _local(named[0].value)  # type: ignore[union-attr]
    before, after = (_offset(line.value) for line in named[1:])  # type: ignore[union-attr]
    if begin is None or before is None or after is None:
        return []
    moments = {begin}
    for line in part.every("RDATE"):
        moments |= {moment for moment in map(_local, line.value.split(",")) if moment}
    last = datetime.date(today.year + YEARS_AHEAD, 12, 31)
    near = datetime.date(today.year - YEARS_BACK, 1, 1)
    repeated = part.first("RRULE")
    if repeated is not None:
        rule = rules.parse(repeated.value)
        until = _local(rule.until) if rule.until else None
        for day in rules.days(rule, begin.date(), near, effort):
            effort.check()
            moment = datetime.datetime.combine(day, begin.time())
            if day > last or (until is not None and moment - before > until):
                break
            moments.add(moment)
    return [(moment, before, after) for moment in moments]


def described(
    calendar: Component, today: datetime.date, effort: Effort
) -> dict[str, datetime.tzinfo]:
    """Return the zones the file describes, by their names."""
    found: dict[str, datetime.tzinfo] = {}
    for part in calendar.parts("VTIMEZONE"):
        named = part.first("TZID")
        try:
            changes = [
                change
                for kind in ("STANDARD", "DAYLIGHT")
                for rule in part.parts(kind)
                for change in _changes(rule, today, effort)
            ]
        except (rules.UnknownRuleError, OverflowError):  # its events are unreadable, not all
            continue
        if named is not None and changes:
            own = DescribedZone(named.text(), changes)
            # In a parameter the name stands without escapes, but not every program knows that.
            found[named.value] = found[named.text()] = own
    return found


def _public(name: str) -> datetime.tzinfo | None:
    try:
        return zoneinfo.ZoneInfo(name)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
        return None


def zone(name: str, own: dict[str, datetime.tzinfo]) -> datetime.tzinfo | None:
    """Return the zone of a `TZID`, None if nobody knows it."""
    candidates = [name]
    if name.startswith("/"):
        parts = name.split("/")
        candidates = ["/".join(parts[-count:]) for count in PREFIXED_PARTS]
    known = (_public(candidate) for candidate in candidates)
    return next((found for found in known if found is not None), None) or own.get(name)
