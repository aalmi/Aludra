"""The check of a calendar before it is stored: its address is fetched once, as a trial.

The answer is the entry, with the name from the calendar where the user left it empty, or the
key of a sentence in `messages` of plugin.json that says what is wrong.
"""

from __future__ import annotations

import datetime
import time
from typing import Any

from frame_kit import net

from . import calendars, events, lines
from .effort import RUN_S, Effort

TIMEOUT_S = 15.0
# As long as it would have beside four others, so that it does not fail later.
READING_S = RUN_S / calendars.CALENDARS_MAX
NOT_ALLOWED, TOO_LARGE, UNREACHABLE = "not_allowed", "too_large", "unreachable"
REDIRECTED, DENIED = "redirected", "denied"
NO_CALENDAR, WEB_PAGE, UNREADABLE = "no_calendar", "web_page", "unreadable"
PAGE_SIGNS = (b"<!doctype html", b"<html")
LOOKED_AT = 1000


def check(request: dict[str, Any]) -> dict[str, Any]:
    """Return the checked entry of `calendars`, or why it cannot be stored."""
    if request["key"] != calendars.SETTING:
        raise ValueError("this setting has no check")
    entry = dict(request["entry"])
    wanted = calendars.calendar(entry)
    if wanted is None:
        return {"refused": NO_CALENDAR}
    try:
        document = calendars.fetch(wanted.address, TIMEOUT_S)
    except net.FetchError as error:
        return {"refused": _reason(error)}
    try:
        found = _tried(document)
    except lines.NotACalendarError:
        start = document[:LOOKED_AT].lower()
        page = any(sign in start for sign in PAGE_SIGNS)
        return {"refused": WEB_PAGE if page else NO_CALENDAR}
    except Exception as error:  # noqa: BLE001 - whatever is wrong with it, it cannot be shown
        print(f"reading ended with {type(error).__name__}")
        return {"refused": UNREADABLE}
    typed = calendars.named(entry.get(calendars.NAME))
    return {"entry": {**entry, calendars.NAME: typed or _name(found) or wanted.name}}


def _tried(document: bytes) -> lines.Component:
    """Read a file to the end, as every fetch will do: what fails there is said now."""
    effort = Effort(READING_S)
    found = lines.parse(document, effort)
    today = datetime.date.fromtimestamp(time.time())
    events.read(found, events.Span(today, today), effort)
    return found


def _name(calendar: lines.Component) -> str | None:
    line = calendar.first("NAME") or calendar.first("X-WR-CALNAME")
    return calendars.named(line.text()) if line else None


def _reason(error: net.FetchError) -> str:
    """Return the key of the sentence for a request that failed."""
    if error.redirected:
        return REDIRECTED
    if error.denied:
        return NOT_ALLOWED
    if error.too_large:
        return TOO_LARGE
    return DENIED if error.status is not None else UNREACHABLE
