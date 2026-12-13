"""Data part of the plugin `fuel`: fuel prices of the stations around the place of the frame.

How often the source may be asked is laid down by its terms (README.md): never more than once
in five minutes without the user doing something, never more than once a minute at all. The
second rule is the `min_gap_s` of plugin.json, which the service enforces.
"""

from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Any

from frame_kit import inputs, net

from . import history, nearby, tankerkoenig

REFRESH_S = 600
# The source asks for requests away from round times: every pause is longer by a random part.
JITTER_S = 120
# After a refusal the source wants to be left alone. A new key or place asks again at once.
BACKOFF_S = 3600
MIN_NEXT_S = 60  # the least the service accepts as `next_s`
DUE_MARGIN_S = inputs.DUE_MARGIN_S  # the service may call a little early. That old is due
STALE_S = history.GAP_S  # prices older than this are not shown as if they still held
MAX_STATIONS = 50
DEFAULT_RADIUS_KM = 5
MIN_RADIUS_KM = 1
MAX_QUERY_LENGTH = 40
KEY_REJECTED, REFUSED, UNAVAILABLE = "key_rejected", "refused", "unavailable"
KEY_REJECTED_STATUS = (401, 403)
REFUSED_STATUS = 429
# The documentation names no wording for a wrong key. A message about the key counts as one.
# Recorded on 28.11.2026 (tests/data/recorded): "Key existiert nicht oder ist deaktiviert" for a
# key the source does not know, "apikey nicht angegeben, falsch, …" for one in the wrong form.
KEY_WORDS = ("key",)
# What is missing, as keys of `messages` in plugin.json: the service shows the sentence to each
# in the language of the frame.
SETUP_KEY = "key"
SETUP_PLACE = "place"
SETUP_SEARCH = "search_loading"
DEFAULT_LANGUAGE = "de"

Data = dict[str, Any]


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the stations around the place with their prices and the course of the prices."""
    settings = request["settings"]
    query = _query(settings, request["context"])
    if not settings.get("key"):
        return {"setup": SETUP_KEY}
    if query is None:
        return {"setup": SETUP_PLACE}
    previous = _previous(request)
    now = int(time.time())
    asked = _time(previous.get("asked"))
    if asked is not None and not _is_due(previous, query, bool(request.get("changed")), now):
        return {"data": previous, "next_s": max(MIN_NEXT_S, asked + _pause(previous) - now)}
    data = _asked(previous, query, settings, now)
    if data["error"] is None:
        language = request["context"].get("language")
        language = language if isinstance(language, str) else DEFAULT_LANGUAGE
        nearby.remember(Path(request["files_dir"]), query, data["stations"], language)
    jitter = random.randrange(JITTER_S + 1)  # noqa: S311 - spreads the requests, guards nothing
    # The course of the prices cannot be fetched again: the service keeps it across restarts,
    # with the last time the prices were seen, so that a long pause shows as a gap.
    keep = {"history": data["history"], "seen": _seen(data)}
    return {"data": data, "next_s": _pause(data) + jitter, "keep": keep}


def search(request: dict[str, Any]) -> dict[str, Any]:
    """Return the stations of the last fetch matching `request["query"]`, for `favourite`."""
    if request["key"] != "favourite":
        raise ValueError("this setting has no search")
    query = _query(request["settings"], request["context"])
    if not request["settings"].get("key"):
        return {"setup": SETUP_KEY}
    if query is None:
        return {"setup": SETUP_PLACE}
    text = str(request["query"]).strip()[:MAX_QUERY_LENGTH]
    results = nearby.matching(Path(request["files_dir"]), query, text)
    return {"setup": SETUP_SEARCH} if results is None else {"results": results}


def _previous(request: dict[str, Any]) -> Data:
    """Return the last `data`. After a restart only what the service kept (course, when seen)."""
    previous = request.get("previous")
    if isinstance(previous, dict):
        return previous
    kept = request.get("kept")
    return (
        {"history": kept.get("history"), "seen": kept.get("seen")} if isinstance(kept, dict) else {}
    )


def _seen(data: Data) -> int | None:
    """Return when the prices of `data` were fetched. After a restart, what the service kept."""
    return _time(data["fetched"] if "fetched" in data else data.get("seen"))


def _query(settings: dict[str, Any], context: dict[str, Any]) -> Data | None:
    """Return what the source is asked for, place and radius. None while the frame has no place."""
    place = inputs.place(context.get("place"))
    if place is None:
        return None
    # The service has checked the setting. A plugin started by hand may be given anything.
    radius = _number(settings.get("radius_km"), MIN_RADIUS_KM, tankerkoenig.MAX_RADIUS_KM)
    return {"place": place, "radius_km": radius or DEFAULT_RADIUS_KM}


def _number(value: Any, lowest: float, highest: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if lowest <= value <= highest else None


def _time(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _pause(data: Data) -> int:
    """Return the seconds to wait after the request that led to `data`."""
    return BACKOFF_S if data.get("error") in (KEY_REJECTED, REFUSED) else REFRESH_S


def _is_for(data: Data, query: Data) -> bool:
    return all(data.get(name) == value for name, value in query.items())


def _is_due(previous: Data, query: Data, changed: bool, now: int) -> bool:
    """Tell whether the source has to be asked: something changed or the pause is over."""
    if changed or not _is_for(previous, query):
        return True
    return inputs.is_due(previous["asked"], now, _pause(previous), DUE_MARGIN_S)


def _asked(previous: Data, query: Data, settings: dict[str, Any], now: int) -> Data:
    """Ask the source once and return the new `data`, also when it gave no usable answer."""
    place = query["place"]
    try:
        found = tankerkoenig.stations(
            place["lat"], place["lon"], query["radius_km"], settings["key"]
        )
    except tankerkoenig.RefusedError as error:
        # Standard output ends up in the log of the service.
        print(f"fuel: the source refuses the request: {error.reason}")
        is_about_key = any(word in error.reason.casefold() for word in KEY_WORDS)
        return _without_answer(previous, query, now, KEY_REJECTED if is_about_key else REFUSED)
    except net.FetchError as error:
        return _without_answer(previous, query, now, _error_code(error))
    favourite = _favourite(settings.get("favourite"))
    stations = [
        station
        for position, station in enumerate(found)
        if position < MAX_STATIONS or station["id"] == favourite
    ]
    return {
        **query,
        "stations": stations,
        "history": history.updated(
            previous.get("history"), stations, favourite, now, _seen(previous)
        ),
        "fetched": now,
        "asked": now,
        "error": None,
    }


def _without_answer(previous: Data, query: Data, now: int, error: str) -> Data:
    """Return `data` after a failed request: the last prices while they are fresh enough."""
    fetched = _time(previous.get("fetched"))
    stations = previous.get("stations")
    is_fresh = fetched is not None and 0 <= now - fetched < STALE_S and _is_for(previous, query)
    return {
        **query,
        "stations": stations if is_fresh and isinstance(stations, list) else [],
        "history": history.interrupted(history.kept(previous.get("history")), _seen(previous), now),
        "fetched": fetched if is_fresh else None,
        "asked": now,
        "error": error,
    }


def _error_code(error: net.FetchError) -> str:
    """Return the word for a failed request that the display turns into a sentence."""
    if error.status in KEY_REJECTED_STATUS:
        return KEY_REJECTED
    return REFUSED if error.status == REFUSED_STATUS else UNAVAILABLE


def _favourite(setting: Any) -> str | None:
    """Return the id of the favourite station, None when none is chosen."""
    value = setting.get("value") if isinstance(setting, dict) else None
    is_id = isinstance(value, str) and tankerkoenig.STATION_ID.fullmatch(value)
    return value if is_id else None
