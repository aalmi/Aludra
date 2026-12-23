"""A part of the day, from one local time to another (`HH:MM`). It may span midnight."""

from __future__ import annotations

import time


def inside(start: str, end: str, now: time.struct_time) -> bool:
    """Tell whether the local time `now` lies in the window. Equal times are an empty one."""
    current = f"{now.tm_hour:02d}:{now.tm_min:02d}"
    if start <= end:
        return start <= current < end
    return current >= start or current < end


def next_edge(start: str, end: str, after: float) -> float:
    """Return when (Unix time) the window next begins or ends after the moment `after`."""
    day = time.localtime(after)
    edges = []
    for edge in (start, end):
        hour, minute = map(int, edge.split(":"))
        for later in (0, 1):  # mktime carries the day over the end of a month
            date = (day.tm_year, day.tm_mon, day.tm_mday + later, hour, minute, 0, 0, 0, -1)
            edges.append(time.mktime(date))
    return min(edge for edge in edges if edge > after)
