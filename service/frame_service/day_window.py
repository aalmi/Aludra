"""A part of the day, from one local time to another (`HH:MM`). It may span midnight."""

from __future__ import annotations

import time


def inside(start: str, end: str, now: time.struct_time) -> bool:
    """Tell whether the local time `now` lies in the window. Equal times are an empty one."""
    current = f"{now.tm_hour:02d}:{now.tm_min:02d}"
    if start <= end:
        return start <= current < end
    return current >= start or current < end
