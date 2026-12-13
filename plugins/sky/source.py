"""Data part of the plugin `sky`: sun and moon for today, calculated without a network."""

from __future__ import annotations

import datetime
import math
import time
from typing import Any

from frame_kit import astro, inputs

REFRESH_S = 600
MIN_NEXT_S = 60
# The new day's times are calculated a moment after midnight, not exactly on it.
AFTER_MIDNIGHT_S = 5
NOON_S = 12 * 3600
FULL_MOON_DEG = 180
NEW_MOON_DEG = 0


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return today's sun and moon for the frame's place. The phase also without a place."""
    now = time.time()
    today = datetime.date.fromtimestamp(now)
    place = inputs.place(request["context"].get("place"))
    sun = None if place is None else astro.sun_times(place["lat"], place["lon"], today)
    moon = _moon_phase(now)
    moon_rise, moon_set = (None, None)
    if place is not None:
        moon_rise, moon_set = astro.moon_times(place["lat"], place["lon"], today)
    moon["rise"], moon["set"] = _whole_second(moon_rise), _whole_second(moon_set)
    data = {
        "place": place,
        "date": today.isoformat(),
        "sun": None if sun is None else {"rise": round(sun[0]), "set": round(sun[1])},
        "polar": None if place is None or sun is not None else _polar(place, today),
        "moon": moon,
        "computed": int(now),
    }
    return {"data": data, "next_s": _seconds_until_recalculation(now, today)}


def _polar(place: dict[str, float], today: datetime.date) -> str:
    """Return "day" when the sun does not set today at the place, "night" when it does not rise.

    Called only for a day without sunrise and sunset: the sun stays on one side of the horizon
    all day, so its height at any moment of the day tells which.
    """
    noon = time.mktime(today.timetuple()) + NOON_S
    height = astro.sun_altitude_deg(noon, place["lat"], place["lon"])
    return "day" if height > astro.SUN_HORIZON_DEG else "night"


def _whole_second(seconds: float | None) -> int | None:
    return None if seconds is None else round(seconds)


def _moon_phase(now: float) -> dict[str, Any]:
    """Return the fields of `moon` that do not depend on the place."""
    phase_deg = astro.moon_phase_deg(now)
    return {
        "phase_deg": round(phase_deg, 1),
        "illuminated_percent": round(astro.illuminated_fraction(phase_deg) * 100),
        "next_full": round(astro.next_phase(now, FULL_MOON_DEG)),
        "next_new": round(astro.next_phase(now, NEW_MOON_DEG)),
    }


def _seconds_until_recalculation(now: float, today: datetime.date) -> int:
    """Return when the service should call again: every ten minutes and right after midnight."""
    midnight = time.mktime((today + datetime.timedelta(days=1)).timetuple())
    return max(MIN_NEXT_S, min(REFRESH_S, math.ceil(midnight - now) + AFTER_MIDNIGHT_S))
