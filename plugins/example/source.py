"""Data part of the plugin `example`: the days until a chosen day of the year.

The smallest complete data part, meant to be copied (docs/plugins.md). It only
calculates. A data part that asks a source uses `from frame_kit import net` and names the
hosts under `network` in plugin.json.
"""

from __future__ import annotations

import datetime
import time
from typing import Any

from . import days

MIN_NEXT_S = 60  # the least the service accepts as `next_s`
AFTER_MIDNIGHT_S = 5  # the next run begins a moment into the new day
# The service counts pauses on a clock that knows nothing of the date: when the date of the
# device is corrected (first contact with a time server after a start without network, set by
# hand), a pause until "midnight" would end at the wrong moment. So the data part looks again
# at least every hour. That costs one short calculation and limits a wrong day to an hour.
LOOK_AGAIN_S = 3600
DEFAULT_ROWS = 5
MAX_ROWS = 8
MAX_QUERY_LENGTH = 40
DEFAULT_LANGUAGE = "de"
# What is missing, as a key of `messages` in plugin.json: the service shows the sentence to it
# in the language of the frame.
SETUP_DAY = "day"


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the days until the chosen day and the days to come, the user's among them."""
    settings = request["settings"]
    chosen_id = _chosen(settings.get("day"))
    if chosen_id is None:
        return {"setup": SETUP_DAY}
    now = time.time()
    today = datetime.date.fromtimestamp(now)
    listed = days.upcoming(today, _language(request["context"]), settings.get("own"))
    data = {
        "today": today.isoformat(),
        "day_of_year": today.timetuple().tm_yday,
        "days_in_year": datetime.date(today.year, 12, 31).timetuple().tm_yday,
        "chosen": next(day for day in listed if day["id"] == chosen_id),
        "upcoming": listed[: _rows(settings.get("rows"))],
        "computed": int(now),
    }
    return {"data": data, "next_s": _seconds_until_next_run(now)}


def search(request: dict[str, Any]) -> dict[str, Any]:
    """Return the days matching `request["query"]` for the setting `day`."""
    if request["key"] != "day":
        raise ValueError("this setting has no search")
    text = str(request["query"]).strip()[:MAX_QUERY_LENGTH]
    return {"results": days.matching(text, _language(request["context"]))}


def _chosen(setting: Any) -> str | None:
    """Return the id of the chosen day, None when none is chosen or it is not a known one."""
    value = setting.get("value") if isinstance(setting, dict) else None
    return value if isinstance(value, str) and value in days.NAMES else None


def _rows(value: Any) -> int:
    # The service has checked the setting. A data part started by hand may be given anything.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DEFAULT_ROWS
    return max(1, min(MAX_ROWS, int(value)))


def _language(context: dict[str, Any]) -> str:
    language = context.get("language")
    return language if isinstance(language, str) else DEFAULT_LANGUAGE


def _seconds_until_next_run(now: float) -> int:
    """Return the seconds until just after local midnight, an hour at most."""
    tomorrow = datetime.date.fromtimestamp(now) + datetime.timedelta(days=1)
    midnight = datetime.datetime.combine(tomorrow, datetime.time()).timestamp()
    return max(MIN_NEXT_S, min(LOOK_AGAIN_S, int(midnight - now) + AFTER_MIDNIGHT_S))
