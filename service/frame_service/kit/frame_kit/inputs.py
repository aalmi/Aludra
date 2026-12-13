"""Checks of what a data part works from: the place of the frame, the age of what it fetched.

Each was written again in several data parts. Here it is once, the same for all.

    from frame_kit import inputs

    place = inputs.place(request["context"].get("place"))   # None: no usable place
    if inputs.is_due(previous_fetched, now, refresh_s=1200): ...
    temperature = inputs.number(answer.get("temp"), -90, 60)  # None: no usable number
"""

from __future__ import annotations

import math
from typing import Any

MAX_LATITUDE = 90
MAX_LONGITUDE = 180
# The service may call a little early (it wakes up in steps). A part that old is fetched then.
DUE_MARGIN_S = 60


def place(value: Any) -> dict[str, float] | None:
    """Return latitude and longitude of a place, None when it is no usable place.

    `value` is the `place` of the context (or a setting of type `place`): an object with
    `lat` and `lon` in degrees. Anything else, a coordinate out of range or of another type
    (`true` too), gives None.
    """
    if not isinstance(value, dict):
        return None
    lat = _coordinate(value.get("lat"), MAX_LATITUDE)
    lon = _coordinate(value.get("lon"), MAX_LONGITUDE)
    return None if lat is None or lon is None else {"lat": lat, "lon": lon}


def is_due(fetched: Any, now: float, refresh_s: float, margin_s: float = DUE_MARGIN_S) -> bool:
    """Tell whether a part has to be fetched again: never fetched, old enough, or from the future.

    `fetched` is when the part was fetched (Unix seconds, as kept in `data`), None or anything
    else if never. A time in the future means the clock of the device was set back: the age is
    unknown then, and waiting for the clock to catch up could take hours.
    """
    if isinstance(fetched, bool) or not isinstance(fetched, (int, float)):
        return True
    return not 0 <= now - fetched < refresh_s - margin_s


def number(value: Any, lowest: float = -math.inf, highest: float = math.inf) -> float | None:
    """Return a number of an answer within the bounds as float, None when it is no usable one.

    `true` and `false` are no numbers, NaN and the infinities are none either, and an integer
    too large for a float (JSON allows any length) gives None instead of an OverflowError.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        found = float(value)
    except OverflowError:
        return None
    return found if math.isfinite(found) and lowest <= found <= highest else None


def _coordinate(value: Any, limit: int) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) <= limit:
        return None
    return float(value)
