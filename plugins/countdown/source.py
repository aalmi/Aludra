"""Data part of the plugin `countdown`: the days until and since the dates of the user.

It only calculates, from the date of the device and the setting `events`. It is called every
hour (`interval_s`) and asks to be called a moment after midnight (`next_s`), when the day changes.
"""

from __future__ import annotations

import datetime
import time
from typing import Any

from . import entries

MIN_NEXT_S = 60  # the least the service accepts as `next_s`
AFTER_MIDNIGHT_S = 5  # the next run begins a moment into the new day
# The service counts pauses on a clock that knows nothing of the date: when the date of the
# device is corrected (first contact with a time server after a start without network, set by
# hand), a pause until "midnight" would end at the wrong moment. So the data part looks again
# every hour (the `interval_s` of plugin.json, `next_s` only ever shortens it). That costs one
# short calculation and limits a wrong day to an hour.
LOOK_AGAIN_S = 3600
MAX_MARKS = 12
# What is missing, as a key of `messages` in plugin.json: the service shows the sentence to it
# in the language of the frame.
SETUP_EVENTS = "events"


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return every entry counted for today, what is due first, and the round numbers to come."""
    settings = request["settings"]
    items = entries.read(settings.get("events"))
    if not items:
        return {"setup": SETUP_EVENTS}
    now = time.time()
    today = datetime.date.fromtimestamp(now)
    # Only an explicit "off" switches the round numbers off.
    listed, ahead = entries.counted(items, today, settings.get("milestones") is not False)
    data = {"today": today.isoformat(), "entries": listed, "marks": ahead[:MAX_MARKS]}
    return {"data": data, "next_s": _seconds_until_next_run(now)}


def _seconds_until_next_run(now: float) -> int:
    """Return the seconds until just after local midnight, an hour at most.

    Midnight is taken from the calendar of the device, so a day of 23 or 25 hours (change to
    and from summer time) ends when it really ends.
    """
    tomorrow = datetime.date.fromtimestamp(now) + datetime.timedelta(days=1)
    midnight = datetime.datetime.combine(tomorrow, datetime.time()).timestamp()
    return max(MIN_NEXT_S, min(LOOK_AGAIN_S, int(midnight - now) + AFTER_MIDNIGHT_S))
