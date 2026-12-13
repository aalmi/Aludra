"""When the card should report itself for something that begins in the night.

Usually shortly before it begins. But the frame rests at night and shows nothing then: for
whatever begins during its rest the card reports while people still look at the frame.
"""

from __future__ import annotations

import datetime
import re
import time
from typing import Any

# Time to get a jacket and go outside.
LEAD_S = 30 * 60
# How long before the rest of the frame the card reports what begins during the rest.
BEFORE_REST_S = 60 * 60
DAY_MIN = 24 * 60
CLOCK_TIME = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")


def alert_at(begins: int, rest: Any) -> int:
    """Return the moment from which the card reports something that begins at `begins`.

    `rest` is the night rest of the frame as `context` names it (`enabled`, `from`, `until`).
    Anything else counts as no rest.
    """
    resting_from = rest_holding(begins, rest)
    if resting_from is None:
        return begins - LEAD_S
    return min(begins - LEAD_S, resting_from - BEFORE_REST_S)


def rest_holding(moment: int, rest: Any) -> int | None:
    """Return the begin of the rest a moment falls into, None when the frame is awake then.

    Begin and end are times on the clock of the device: on the nights the clock is put forward
    or back the rest is an hour shorter or longer, as the screen of the frame keeps it.
    """
    if not isinstance(rest, dict) or rest.get("enabled") is not True:
        return None
    first, last = _minutes(rest.get("from")), _minutes(rest.get("until"))
    if first is None or last is None:
        return None
    length = datetime.timedelta(minutes=(last - first) % DAY_MIN)
    day = datetime.date.fromtimestamp(moment)
    for back in (1, 0):
        begins = datetime.datetime.combine(
            day - datetime.timedelta(days=back), datetime.time(first // 60, first % 60)
        )
        begin = _local_seconds(begins)
        if begin <= moment < _local_seconds(begins + length):
            return begin
    return None


def _local_seconds(clock: datetime.datetime) -> int:
    """Return a time on the clock of the device (without zone) as Unix seconds."""
    return int(time.mktime(clock.timetuple()))  # tm_isdst -1: the zone rules decide


def _minutes(clock: Any) -> int | None:
    """Return a time of day "HH:MM" as minutes after midnight."""
    found = CLOCK_TIME.fullmatch(clock) if isinstance(clock, str) else None
    return None if found is None else int(found[1]) * 60 + int(found[2])
