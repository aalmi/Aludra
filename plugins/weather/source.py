"""Data part of the plugin `weather`: current weather, forecast and air quality of the place."""

from __future__ import annotations

import datetime
import time
from typing import Any

from frame_kit import astro, inputs

from . import open_meteo

REFRESH_S = 1200
MIN_NEXT_S = 60
FORECAST_KEYS = ("current", "days", "hours", "uv_index_max")
# How long a part stays visible while its source fails. The current temperature and the next
# hours are what the card shows first. Three hours old they can be several degrees off and
# speak of weather that has passed. By then the service has asked again about ten times
# (growing pauses up to 20 min), so the failure is no blip. The page of API version 1 hid
# weather after the same time.
MAX_AGE_S = 3 * 3600
# What stands in for a forecast that is too old: nothing to show, and the word that says why.
EXPIRED_FORECAST: dict[str, Any] = {"current": None, "days": [], "hours": [], "uv_index_max": None}
UNAVAILABLE = "unavailable"
# The moon is taken at noon of the day, so that its phase changes once a day, not with every call.
NOON_S = 12 * 3600
# The key of the sentence in `messages` of plugin.json. The service shows it in the language of
# the frame.
SETUP_PLACE = "place"


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the weather of the frame's place, fetching only the parts that are due."""
    place = inputs.place(request["context"].get("place"))
    if place is None:
        return {"setup": SETUP_PLACE}
    now = int(time.time())
    previous = _previous_for(request.get("previous"), place)
    forecast, forecast_at, forecast_failed = _forecast_part(place, previous, now)
    air, air_at, air_failed = _air_part(place, previous, now)
    data = {
        "place": place,
        **forecast,
        **_sky(place, now),
        "air": air,
        "fetched": {"forecast": forecast_at, "air": air_at},
        "error": UNAVAILABLE if forecast_at is None else None,
    }
    # A failed part does not count: the service repeats an incomplete run with growing pauses,
    # and "due now" would cut them down to a request every minute.
    waiting = [
        at for at, failed in ((forecast_at, forecast_failed), (air_at, air_failed)) if not failed
    ]
    result: dict[str, Any] = {"data": data, "next_s": _seconds_until_due(tuple(waiting), now)}
    if forecast_failed or air_failed:
        result["incomplete"] = True
    return result


def _sky(place: dict[str, float], now: int) -> dict[str, Any]:
    """Return sunrise and sunset of today and the phase of the moon, for the picture of the sky.

    `sun` is None on a day without sunrise or sunset (polar day and night).
    """
    today = datetime.date.fromtimestamp(now)
    times = astro.sun_times(place["lat"], place["lon"], today)
    noon = time.mktime(today.timetuple()) + NOON_S
    return {
        "sun": None if times is None else {"rise": round(times[0]), "set": round(times[1])},
        "moon_phase_deg": round(astro.moon_phase_deg(noon), 1),
    }


def _previous_for(previous: Any, place: dict[str, float]) -> dict[str, Any] | None:
    """Return the last data if it is complete and for this place, else None.

    Its forecast may have been dropped for its age (`fetched.forecast` None). Its air quality
    still counts then, and goes by its own age.
    """
    if not isinstance(previous, dict) or previous.get("place") != place:
        return None
    if not isinstance(previous.get("fetched"), dict):
        return None
    if any(key not in previous for key in FORECAST_KEYS):
        return None
    return previous


def _is_time(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_recent(fetched_at: int, now: int) -> bool:
    """Tell whether a part fetched then may still be shown while its source fails."""
    return 0 <= now - fetched_at < MAX_AGE_S


def _forecast_part(
    place: dict[str, float], previous: dict[str, Any] | None, now: int
) -> tuple[dict[str, Any], int | None, bool]:
    """Return the forecast fields, when they were fetched and whether fetching failed.

    While the source fails the last forecast stays visible up to `MAX_AGE_S`, then it is
    replaced by `EXPIRED_FORECAST` (fetched at None). Only without any earlier data does a
    failure raise: then there is nothing to show at all.
    """
    kept_at = None if previous is None else previous["fetched"].get("forecast")
    kept_at = kept_at if _is_time(kept_at) else None
    if previous is not None and kept_at is not None and not inputs.is_due(kept_at, now, REFRESH_S):
        return {key: previous[key] for key in FORECAST_KEYS}, kept_at, False
    try:
        return open_meteo.fetch_forecast(place["lat"], place["lon"]), now, False
    except open_meteo.FETCH_ERRORS:
        if previous is None:
            raise
        # "incomplete" makes the service call again soon. A run after the forecast was dropped
        # goes on as well, so that the air quality is fetched or dropped by its own age.
        if kept_at is None or not _is_recent(kept_at, now):
            return dict(EXPIRED_FORECAST), None, True
        return {key: previous[key] for key in FORECAST_KEYS}, kept_at, True


def _air_part(
    place: dict[str, float], previous: dict[str, Any] | None, now: int
) -> tuple[dict[str, Any] | None, int | None, bool]:
    """Return the `air` object, when it was fetched and whether fetching failed."""
    kept, kept_at = _previous_air(previous)
    if kept_at is not None and not inputs.is_due(kept_at, now, REFRESH_S):
        return kept, kept_at, False
    try:
        return open_meteo.fetch_air(place["lat"], place["lon"]), now, False
    except open_meteo.FETCH_ERRORS:
        # Air quality is an extra: the weather is shown without it or with the last values.
        if kept_at is None or not _is_recent(kept_at, now):
            return None, None, True
        return kept, kept_at, True


def _previous_air(previous: dict[str, Any] | None) -> tuple[dict[str, Any] | None, int | None]:
    """Return the last `air` object and when it was fetched, (None, None) if there is none."""
    if previous is None:
        return None, None
    air, fetched_at = previous.get("air"), previous["fetched"].get("air")
    if not isinstance(air, dict) or not _is_time(fetched_at):
        return None, None
    return air, fetched_at


def _seconds_until_due(fetched: tuple[int | None, ...], now: int) -> int:
    """Return when the service should call again: as soon as the earliest part is due."""
    waits = [MIN_NEXT_S if at is None else REFRESH_S - (now - at) for at in fetched]
    return max(MIN_NEXT_S, min([REFRESH_S, *waits]))
