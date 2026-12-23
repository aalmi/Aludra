"""Invented calendars for the tests, written as the usual programs write them."""

from __future__ import annotations

ZONE = """BEGIN:VTIMEZONE
TZID:W. Europe Standard Time
BEGIN:STANDARD
DTSTART:16010101T030000
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=10
END:STANDARD
BEGIN:DAYLIGHT
DTSTART:16010101T020000
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=-1SU;BYMONTH=3
END:DAYLIGHT
END:VTIMEZONE"""


def event(start: str, *more: str, title: str = "Termin", uid: str = "a@example.org") -> str:
    """Return one event. `start` is the line without its name: `;TZID=...:2026...`."""
    return "\n".join(
        ["BEGIN:VEVENT", f"UID:{uid}", f"SUMMARY:{title}", f"DTSTART{start}", *more, "END:VEVENT"]
    )


def file(*parts: str, name: str = "Familie") -> bytes:
    """Return a calendar file with these parts."""
    head = ["BEGIN:VCALENDAR", "VERSION:2.0", f"X-WR-CALNAME:{name}"]
    return "\r\n".join("\n".join([*head, *parts, "END:VCALENDAR", ""]).split("\n")).encode()
