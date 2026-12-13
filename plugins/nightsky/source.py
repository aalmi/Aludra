"""Data part of the plugin `nightsky`: whether the coming night is worth a look outside.

Meteor showers are calculated, also without a network. For aurora the Kp forecast of NOAA is
asked, and (only when there is something to announce) Open-Meteo for the clouds of the
night. What is announced and why so cautiously is laid down in README.md.
"""

from __future__ import annotations

import time
from typing import Any

from frame_kit import inputs, net

from . import alerts, aurora, clouds, meteors, showers
from . import night as nights

UPCOMING_SHOWERS = 4
# A forecast older than this says nothing about tonight. Better no word than an old one.
FORECAST_KEPT_S = 6 * 3600
UNAVAILABLE = "unavailable"
# The interval of plugin.json: a moment further ahead than that is met by the next run anyway.
INTERVAL_S = 3600
# The run for a moment comes just after it, so that the display already counts it as passed.
AFTER_S = 5
# What is missing, as a key of `messages` in plugin.json: the service shows the sentence to it
# in the language of the frame.
SETUP_PLACE = "place"

Data = dict[str, Any]


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the coming night at the place of the frame and what it promises."""
    place = inputs.place(request["context"].get("place"))
    if place is None:
        return {"setup": SETUP_PLACE}
    settings, now = request["settings"], int(time.time())
    data: Data = {
        "place": place,
        "night": None,
        "meteors": None,
        "aurora": None,
        "clouds": None,
        "upcoming": showers.upcoming(now, UPCOMING_SHOWERS),
        "fetched": now,
        "error": None,
    }
    night = nights.coming(place["lat"], place["lon"], now)
    kept_kp = False
    if night is not None:
        data["night"] = night.described()
        if settings.get("meteors") is not False:
            data["meteors"] = meteors.best(night)
        if settings.get("aurora") is not False:
            data["aurora"], kept_kp = _aurora(request, night, now)
            data["error"] = UNAVAILABLE if data["aurora"] is None else None
        _add_alerts(data, request["context"].get("night"))
        if settings.get("clouds") is not False and request.get("online") is not False:
            data["clouds"] = _clouds(data)
    result: dict[str, Any] = {"data": data}
    next_s = _next_s(data, now)
    if next_s is not None:
        result["next_s"] = next_s
    if data["error"] or kept_kp or _without_clouds(data, settings):
        result["incomplete"] = True
    return result


def _without_clouds(data: Data, settings: dict[str, Any]) -> bool:
    """Tell whether the night announces something without the cloud forecast it wants.

    It is announced all the same (README.md), but not for up to an hour without another try:
    the result is `incomplete`, as with a Kp forecast that was kept over a failure.
    """
    wants_clouds = settings.get("clouds") is not False and bool(_events(data))
    return wants_clouds and data["clouds"] is None


def _next_s(data: Data, now: int) -> int | None:
    """Return the seconds until the card changes by the clock. None if not within the interval.

    The display decides from its clock whether the card is there and whether it reports itself,
    and that clock rests while the card is out of view: a new `data` just after each such moment
    (the card appears, reports itself, an announcement begins or ends) wakes it.
    """
    moments = [] if data["night"] is None else [data["night"]["show_from"]]
    for event in _events(data):
        moments += [event.get("alert_at"), event["from"], event["until"]]
    ahead = [moment - now for moment in moments if isinstance(moment, int) and moment > now]
    soonest = min(ahead, default=INTERVAL_S)
    return soonest + AFTER_S if soonest < INTERVAL_S else None


def _aurora(request: dict[str, Any], night: nights.Night, now: int) -> tuple[Data | None, bool]:
    """Return the level of aurora for the night (None when no fresh forecast is to be had).

    And whether it comes from a forecast kept over a failure.
    """
    rows, fetched, kept = _forecast(request, now)
    sensitivity = request["settings"].get("sensitivity")
    found = aurora.judged(rows, night, str(sensitivity), now) if rows else None
    return (None, False) if found is None else ({**found, "fetched": fetched}, kept)


def _forecast(request: dict[str, Any], now: int) -> tuple[list[aurora.Row], int, bool]:
    """Return the Kp forecast, when it was fetched and whether it is the last one kept.

    A new one if it comes, else the last while fresh.
    """
    if request.get("online") is not False:
        try:
            return aurora.fetch_rows(), now, False
        except (net.FetchError, ValueError) as error:
            # Standard output ends up in the log of the service. Meteors go on without.
            print(f"nightsky: no Kp forecast: {error}")
    previous = request.get("previous")
    kept = previous.get("aurora") if isinstance(previous, dict) else None
    fetched = kept.get("fetched") if isinstance(kept, dict) else None
    if isinstance(fetched, int) and 0 <= now - fetched <= FORECAST_KEPT_S:
        return aurora.kept_rows(previous), fetched, True
    return [], now, False


def _events(data: Data) -> list[Data]:
    """Return what the night has to announce: a shower, aurora that is at least possible."""
    found = [data["meteors"], data["aurora"]]
    return [event for event in found if event is not None and event.get("from") is not None]


def _add_alerts(data: Data, rest: Any) -> None:
    """Note with each announcement from when the card reports it."""
    if data["aurora"] is not None:
        data["aurora"]["alert_at"] = None
    for event in _events(data):
        event["alert_at"] = alerts.alert_at(event["from"], rest)


def _clouds(data: Data) -> Data | None:
    """Return the clouds over what the night announces. None without that or without a forecast."""
    events = _events(data)
    if not events:
        return None
    begin = min(event["from"] for event in events)
    end = max(event["until"] for event in events)
    try:
        cover = clouds.fetch_cover(data["place"]["lat"], data["place"]["lon"])
    except (net.FetchError, ValueError) as error:
        print(f"nightsky: no cloud forecast, announcing without: {error}")
        return None
    return clouds.described(cover, begin, end)
