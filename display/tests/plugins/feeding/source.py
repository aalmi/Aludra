"""Data part of the test plugin `feeding`: a list of own feeds that is checked before storing.

Nothing is fetched. `check` answers as the plugin `news` would for an address that holds a
feed, with the name of the feed where none was typed. An address with "kein-feed" in it holds
none, one with "langsam" in it takes three seconds. The stand-in service of the display
(display/tests/mock_entry_check.py) gives the same answers. The list `private` holds addresses
that are secret (`secret`): they never come back to a surface.
"""

from __future__ import annotations

import time
from typing import Any

FEED_NAME = "Mein Feed"
NO_FEED, SLOW, SLOW_S = "kein-feed", "langsam", 3.0


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the stored feeds as the data: the plugin has nothing of its own to show."""
    return {"data": {"feeds": request["settings"].get("feeds", [])}}


def check(request: dict[str, Any]) -> dict[str, Any]:
    """Return the entry with a name, or why it cannot be stored."""
    entry = dict(request["entry"])
    if SLOW in entry["address"]:
        time.sleep(SLOW_S)
    if NO_FEED in entry["address"]:
        return {"refused": "own_no_feed"}
    return {"entry": {**entry, "name": entry["name"] or FEED_NAME}}
