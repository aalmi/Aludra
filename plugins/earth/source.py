"""Data part of the plugin `earth`: where the sun stands and what it means at the frame's place.

Pure calculation, no network. The display part draws the globe from `sun` and moves the sun on
with its own clock (15 degrees per hour to the west), so this runs only once an hour: within
an hour the equation of time and the sun's latitude drift by less than 0.02 degrees. What does
not follow from the clock alone (when day, twilight and night begin at the place) is listed
ahead as `events`. The same for the two days before stands in `earlier`: should the clock of
the device be set back, the display finds the state of the corrected time there instead of
showing the one of `computed` until the next run.
"""

from __future__ import annotations

import datetime
import time
from typing import Any

from frame_kit import astro, inputs

REFRESH_S = 3600
# How far ahead the changes at the place are listed. Far more than the time until the next run.
AHEAD_S = 48 * 3600
# How far back they are listed, for a clock that is set back after this run.
BEHIND_S = 48 * 3600
# The days whose crossings are looked at: from three days before to two days after.
DAYS_AROUND = (-3, -2, -1, 0, 1, 2)
DAY = "day"
TWILIGHT = "twilight"
NIGHT = "night"
# What the sun does at the place, and the state that begins with it. Twilight is the civil one:
# the sun less than 6 degrees below the horizon.
STATE_AFTER = {"dawn": TWILIGHT, "rise": DAY, "set": TWILIGHT, "dusk": NIGHT}
# The heights of the sun's centre each state stands for, and how far the height may lie outside
# before it overrules the last crossing. The crossings are right to a minute, near the poles
# rougher, and the sun climbs slowly there: a degree is wide enough for both.
HEIGHTS = {
    DAY: (astro.SUN_HORIZON_DEG, 90.0),
    TWILIGHT: (float(astro.CIVIL_DEG), astro.SUN_HORIZON_DEG),
    NIGHT: (-90.0, float(astro.CIVIL_DEG)),
}
STATE_SLACK_DEG = 1.0


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return where the sun is in the zenith now and, with a place, day and night there."""
    now = time.time()
    sun_lat, sun_lon = astro.subsolar_point(now)
    place = inputs.place(request["context"].get("place"))
    data: dict[str, Any] = {
        "computed": int(now),
        "sun": {"lat": round(sun_lat, 3), "lon": round(sun_lon, 3)},
        "place": place,
        "state": None,
        "events": [],
        "earlier": [],
    }
    if place is not None:
        crossings = _crossings(place["lat"], place["lon"], now)
        data["state"] = _state(crossings, place, now)
        data["events"] = _listed(crossings, now, now + AHEAD_S)
        data["earlier"] = _listed(crossings, now - BEHIND_S, now)
    return {"data": data, "next_s": REFRESH_S}


def _listed(crossings: list[tuple[float, str]], after: float, until: float) -> list[Any]:
    """Return the crossings later than `after` and up to `until`, as the display reads them."""
    return [{"at": round(at), "kind": kind} for at, kind in crossings if after < at <= until]


def _crossings(lat: float, lon: float, now: float) -> list[tuple[float, str]]:
    """Return when the sun crosses horizon and twilight height around `now`, in order of time."""
    today = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date()
    found: list[tuple[float, str]] = []
    for offset in DAYS_AROUND:
        day = today + datetime.timedelta(days=offset)
        horizon = astro.sun_times(lat, lon, day)
        if horizon is not None:
            found += [(horizon[0], "rise"), (horizon[1], "set")]
        twilight = astro.sun_times(lat, lon, day, astro.CIVIL_DEG)
        if twilight is not None:
            found += [(twilight[0], "dawn"), (twilight[1], "dusk")]
    return sorted(found)


def _state(crossings: list[tuple[float, str]], place: dict[str, float], now: float) -> str:
    """Return day, twilight or night at the place: what began with the last crossing.

    Taken from the crossings rather than from the height of the sun, so that state and events
    never contradict each other. The height decides where the sun crosses nothing for days, and
    where it plainly contradicts the last crossing: `sun_times` looks for crossings around noon,
    so on the day a polar day begins it misses the rise shortly after midnight, and the set of
    the evening before would otherwise leave a day of "twilight" under a high sun.
    """
    altitude = astro.sun_altitude_deg(now, place["lat"], place["lon"])
    passed = [kind for at, kind in crossings if at <= now]
    if passed and _fits(STATE_AFTER[passed[-1]], altitude):
        return STATE_AFTER[passed[-1]]
    if altitude > astro.SUN_HORIZON_DEG:
        return DAY
    return TWILIGHT if altitude > astro.CIVIL_DEG else NIGHT


def _fits(state: str, altitude: float) -> bool:
    """Tell whether a state fits the height of the sun, give or take `STATE_SLACK_DEG`."""
    lowest, highest = HEIGHTS[state]
    return lowest - STATE_SLACK_DEG <= altitude <= highest + STATE_SLACK_DEG
