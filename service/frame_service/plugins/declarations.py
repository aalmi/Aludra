"""What a plugin declares about itself beyond its settings.

What it needs from the frame (`uses`), which secrets it makes visible (`reveals`), how it
may be fetched while its large view is open (`live_interval_s`) and where it has something
to show (`area`). Each function checks one of these fields of a `plugin.json` and raises
`DeclarationError` naming the fault. The contract is docs/plugins.md.
"""

from __future__ import annotations

import re
from typing import Any

# Parts of the context of the frame a plugin may ask for.
CONTEXT_FIELDS = ("place", "country", "language", "night")
# What the user may allow or forbid per plugin.
PERMISSIONS = ("photos", "current_photo", "attention", "slideshow")
USES = CONTEXT_FIELDS + PERMISSIONS
# Permissions a plugin of the user does not have until the user gives them.
ASKED_FIRST = ("photos", "current_photo")
MIN_LIVE_INTERVAL_S = 10
LATITUDE_MAX, LONGITUDE_MAX = 90, 180
AREA_NUMBERS = 4
# A file or folder inside the plugin: no way out of it.
INNER_PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*")


class DeclarationError(ValueError):
    """A declaration of a plugin is not valid. The message says why."""


def _require(condition: object, message: str) -> None:
    if not condition:
        raise DeclarationError(message)


def _whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def uses(raw: Any) -> tuple[str, ...]:
    """Return what the plugin needs from the frame."""
    known = isinstance(raw, list) and all(entry in USES for entry in raw)
    _require(known, f"uses may only name {', '.join(USES)}")
    return tuple(dict.fromkeys(raw))


def reveals(raw: Any, secret_keys: set[str]) -> tuple[str, ...]:
    """Return the keys of the secrets the plugin makes visible in its data."""
    valid = isinstance(raw, list) and all(isinstance(key, str) for key in raw)
    _require(valid and set(raw) <= secret_keys, "reveals may only name settings of type secret")
    return tuple(dict.fromkeys(raw))


def live_interval(raw: Any, interval_s: int | None, min_gap_s: int, detail: bool) -> int | None:
    """Return the seconds between two fetches while the large view is open, if declared."""
    if raw is None:
        return None
    _require(interval_s is not None and detail, "live_interval_s needs interval_s and a large view")
    lowest = max(MIN_LIVE_INTERVAL_S, min_gap_s)
    valid = _whole(raw) and interval_s is not None and lowest <= raw < interval_s
    _require(valid, f"live_interval_s must be a whole number from {lowest} to below interval_s")
    return int(raw)


def area(raw: Any) -> tuple[float, float, float, float] | None:
    """Return the rectangle (south, west, north, east) in which the plugin has something to show."""
    if raw is None:
        return None
    numbers = isinstance(raw, list) and all(
        isinstance(value, (int, float)) and not isinstance(value, bool) for value in raw
    )
    _require(numbers and len(raw) == AREA_NUMBERS, "area must be four numbers")
    # Compared before anything is made a float: a whole number of 400 digits is none.
    south, west, north, east = raw
    inside = abs(south) <= LATITUDE_MAX and abs(north) <= LATITUDE_MAX
    inside = inside and abs(west) <= LONGITUDE_MAX and abs(east) <= LONGITUDE_MAX
    _require(inside and south < north, "area must be south, west, north, east in degrees")
    return float(south), float(west), float(north), float(east)
