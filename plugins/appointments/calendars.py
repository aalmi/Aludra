"""The calendars the user entered (setting `calendars`), and fetching one of them.

An address is a secret: whoever knows it reads the whole calendar. It never goes into `data`,
into the log or into a sentence. A calendar is told apart by a digest of its address.
"""

from __future__ import annotations

import hashlib
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from frame_kit import net

from . import events

SETTING = "calendars"
ADDRESS, NAME, COLOUR = "address", "name", "colour"
NAME_LENGTH = 30
CALENDARS_MAX = 5
COLOURS = ("blue", "green", "orange", "red", "purple", "teal", "yellow", "pink")
# Years of appointments of a whole family stay below this.
LIMIT_BYTES = 6_000_000
HEADERS = {"Accept": "text/calendar"}


class Calendar(NamedTuple):
    """One calendar as the user entered it."""

    id: str
    address: str
    name: str
    colour: str


def read(settings: dict[str, Any]) -> list[Calendar]:
    """Return the usable calendars of the settings in the order of the user."""
    entries = settings.get(SETTING)
    found = [calendar(entry) for entry in entries] if isinstance(entries, list) else []
    return [entry for entry in found if entry is not None][:CALENDARS_MAX]


def named(text: object) -> str | None:
    """Return a name as the setting takes it (`pattern` in plugin.json), None for an empty one."""
    plain = text.replace("<", " ").replace(">", " ") if isinstance(text, str) else ""
    return events.clean(plain, NAME_LENGTH)


def calendar(entry: object) -> Calendar | None:
    """Return the calendar of one entry, None if the entry is unusable."""
    if not isinstance(entry, dict):
        return None
    address, name, colour = entry.get(ADDRESS), entry.get(NAME), entry.get(COLOUR)
    host = urlsplit(address).hostname if isinstance(address, str) else None
    if not isinstance(address, str) or not address.startswith("https://") or not host:
        return None
    return Calendar(
        id=hashlib.sha256(address.encode()).hexdigest()[:12],
        address=address,
        name=named(name) or host[:NAME_LENGTH],
        colour=colour if colour in COLOURS else COLOURS[0],
    )


def fetch(address: str, timeout_s: float) -> bytes:
    """Return the file behind an address. Raises net.FetchError, which never names it."""
    return net.get_bytes(address, headers=HEADERS, limit_bytes=LIMIT_BYTES, timeout_s=timeout_s)
