"""Data part of the plugin `appointments`: the next appointments of the calendars of the user.

It fetches every calendar (an address the user entered, iCalendar), works out what takes place
from today on (events.py) and puts it in order. The addresses are secrets. Of an appointment
only what is shown goes on: title, place and time, no notes and no guests.
"""

from __future__ import annotations

import datetime
import time
from typing import Any

from frame_kit import net

from . import calendars, events, lines
from .calendars import Calendar
from .checking import check as check  # noqa: PLC0414 - the service calls `source.check`
from .effort import RUN_S, Effort

DAYS_AHEAD = 30
EVENTS_MAX = 200
# Of the time of a calendar (effort.py) fetching may take this part. The rest is for reading.
FETCHING_PART = 0.7
OK, STALE, DENIED, UNREADABLE = "ok", "stale", "denied", "unreadable"
# The server answers, but this address leads to no calendar any more: a new one is needed.
GONE = (401, 403, 404, 410)
SETUP_CALENDARS = "calendars"
Data = dict[str, Any]


def fetch(request: Data) -> Data:
    """Return the appointments of the next days of all calendars."""
    wanted = calendars.read(request["settings"])
    if not wanted:
        return {"setup": SETUP_CALENDARS}
    today = datetime.date.fromtimestamp(time.time())
    span = events.Span(today, today + datetime.timedelta(days=DAYS_AHEAD))
    before = _before(request.get("previous"))
    ends, results = time.monotonic() + RUN_S, []
    for number, entry in enumerate(wanted):
        share = (ends - time.monotonic()) / (len(wanted) - number)
        results.append(_calendar(entry, span, max(1.0, share), before.get(entry.id)))
    if all(result["state"] == STALE for result in results):
        raise RuntimeError("no calendar could be read")  # what was there stays, as old
    answer: Data = {"data": _merged(results, today)}
    if any(result["state"] == STALE for result in results):
        answer["incomplete"] = True
    return answer


def _calendar(entry: Calendar, span: events.Span, time_s: float, before: Data | None) -> Data:
    """Return what is known of a calendar: read now, else what it had the last time."""
    known = {"name": entry.name, "colour": entry.colour, "id": entry.id}
    effort = Effort(time_s)
    try:
        document = calendars.fetch(entry.address, time_s * FETCHING_PART)
        found = events.read(lines.parse(document, effort), span, effort)
    except net.FetchError as error:
        state = DENIED if error.status in GONE else STALE
    except lines.CutOffError:
        state = STALE
    except lines.NotACalendarError:
        state = DENIED
    except Exception as error:  # noqa: BLE001 - one bad file must not take the others along
        state = UNREADABLE
        print(f"reading ended with {type(error).__name__}")  # its text may hold the content
    else:
        now = int(time.time())
        return {**known, "state": OK, "as_of": now, "partly": found.partly, "events": found.events}
    print(f"a calendar could not be read ({state})")
    kept = before or {"as_of": None, "partly": False, "events": []}
    return {**known, "state": state, **kept}


def _before(previous: Any) -> dict[str, Data]:
    """Return the calendars of the last result with their appointments, by their id."""
    try:
        return {
            entry["id"]: {
                "as_of": entry["as_of"],
                "partly": entry["partly"],
                "events": [
                    {key: value for key, value in event.items() if key != "calendar"}
                    for event in previous["events"]
                    if event["calendar"] == number
                ],
            }
            for number, entry in enumerate(previous["calendars"])
        }
    except (TypeError, KeyError, AttributeError):
        return {}


def _merged(results: list[Data], today: datetime.date) -> Data:
    """Return the calendars and all appointments in one order, each with its calendar."""
    first = today.isoformat()
    merged = [
        {**event, "calendar": number}
        for number, result in enumerate(results)
        for event in result["events"]
        if event["last_day"] >= first
    ]
    merged.sort(key=lambda event: _place(event, first))
    described = [
        {key: value for key, value in result.items() if key != "events"} for result in results
    ]
    cut = len(merged) > EVENTS_MAX
    return {"calendars": described, "events": merged[:EVENTS_MAX], "cut": cut}


def _place(event: Data, today: str) -> tuple[str, bool, int, str]:
    """Return where an appointment stands. One that began before today stands with today."""
    day, starts, title = events.order(event)
    begun = day < today
    return (max(day, today), not begun and event["starts"] is not None, starts, title)
