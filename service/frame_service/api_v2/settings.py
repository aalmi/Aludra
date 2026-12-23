"""The core settings as API version 2 shows and accepts them.

They are stored under the names and with the types the API uses (`settings.py`). A value
that does not fit is refused with an error.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from .. import fullscreen
from ..settings import MAIN_PHOTOS, checked

# What `POST /api/v2/settings` may change (the pinned photo has a route of its own).
ACCEPTED = frozenset(
    {
        "interval_s",
        "shuffle",
        "fit",
        "caption",
        "transition",
        "fullscreen",
        "fullscreen_zoom",
        "fullscreen_clock",
        "fullscreen_schedule",
        "fullscreen_from",
        "fullscreen_until",
        "fullscreen_now",
        "rotation",
        "brightness",
        "night_enabled",
        "night_from",
        "night_until",
        "place",
        "bar_side",
        "main",
        "country",
        "language",
        "time_zone",
        "place_names",
        "place_names_service",
    }
)
SLIDESHOW = (
    "interval_s",
    "shuffle",
    "fit",
    "caption",
    "transition",
    "fullscreen",
    "fullscreen_zoom",
    "fullscreen_clock",
)


class InvalidSettingError(ValueError):
    """A setting is unknown or its value does not fit. `key` names it."""

    def __init__(self, key: str) -> None:
        """Remember the key."""
        super().__init__(key)
        self.key = key


def accepted(wanted: Mapping[str, Any], plugin_ids: set[str]) -> dict[str, Any]:
    """Check a body of `POST /api/v2/settings` and return the core settings to store.

    Raises InvalidSettingError for the first key that is unknown or does not fit.
    """
    core: dict[str, Any] = {}
    for key, value in wanted.items():
        if key not in ACCEPTED:
            raise InvalidSettingError(key)
        # A list or an object as `main` cannot even be looked up among the ids (TypeError).
        if key == "main" and not (isinstance(value, str) and value in {MAIN_PHOTOS, *plugin_ids}):
            raise InvalidSettingError(key)
        try:
            # Not stored under its name: `fullscreen.chosen` makes a setting of it.
            stands_for = "fullscreen" if key == fullscreen.NOW else key
            core[key] = checked(stands_for, value)
        except ValueError:
            raise InvalidSettingError(key) from None
    if "country" in core:
        core["country_decided"] = True  # chosen: the first start does not ask again
    if "language" in core:
        core["language_decided"] = True  # chosen: the first start does not ask again
    if "place_names" in core:
        core["place_names_decided"] = True  # yes or no: the user has decided, nobody asks again
    return core


def slideshow_view(core: Mapping[str, Any]) -> dict[str, Any]:
    """Return the slideshow settings."""
    return {key: core[key] for key in SLIDESHOW} | fullscreen.view(core, time.time())


def main_view(core: Mapping[str, Any], plugin_ids: set[str]) -> str:
    """Return what the large area shows: `photos` or the id of an existing plugin."""
    main: str = core["main"]
    return main if main in plugin_ids else MAIN_PHOTOS
