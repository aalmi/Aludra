"""The settings of the frame: `settings.json`, the one file that holds what the user chose.

Three sections: `core` (slideshow, screen, night rest, place, country, language, place
names, the pinned photo, with the names and types of API version 2), `plugins` (per
plugin: switched on, settings, permissions) and `order` (the plugins as the user arranged
them). `format` names the layout of the file (`settings_format.py`). Nothing in it is
secret: values of `secret` settings and the Wi-Fi credentials live in `secrets.json`
(`secret_store.py`).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

from . import countries, files, fullscreen, languages, settings_format
from .document_store import Document, DocumentStore
from .system import time_zone
from .write_window import WriteWindow

FILE_MODE = 0o600
INTERVAL_S = range(3, 86401)
BRIGHTNESS = range(5, 101)
ROTATIONS = (0, 90, 180, 270)
FITS = ("contain", "cover")
SIDES = ("right", "left")
MAIN_PHOTOS = "photos"
LATITUDE_MAX, LONGITUDE_MAX = 90, 180
NAME_MAX, MAIN_MAX, PLACE_SERVICE_MAX = 80, 64, 200
# Longer than any path a file system hands out: a photo that exists can always be pinned.
PINNED_MAX = 5000
PINNED_KINDS = ("internal:", "card:")
# fullmatch with [0-9]: `$` would accept a trailing line break, `\d` digits of other scripts.
TIME_OF_DAY = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
# The plugins the service switched off because country or place no longer fit (`country_paused`).
PLUGIN_ID = re.compile(r"[a-z][a-z0-9_]{1,30}")
PAUSED_MAX = 64
# The address of a service for place names: encrypted, and without a query (the frame adds its
# own). The empty text stands for the public service of OpenStreetMap.
PLACE_SERVICE = re.compile(
    r"(https://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?)?"
)
# Everything that ends a line in some reader.
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")

Check = Callable[[Any], Any]
# Works out the values to set: (values asked for, core before) -> values.
Complete = Callable[[Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]]
# What else changes with the core in the same write: (core before, core after, document).
Follow = Callable[[dict[str, Any], dict[str, Any], Document], None]


def defaults(rotation: int) -> dict[str, Any]:
    """Return the value every core setting has until it is changed.

    `rotation` is the one the device description names (`display.default_rotation`): how
    far the picture has to be turned depends on how the screen is built into the device.
    """
    return {
        "interval_s": 10,
        "shuffle": True,
        "fit": "contain",
        "caption": True,
        "transition": True,
        **fullscreen.DEFAULTS,
        "rotation": rotation,
        "brightness": 100,
        "night_enabled": False,
        "night_from": "23:00",
        "night_until": "07:00",
        "place": None,
        "bar_side": "right",
        "main": MAIN_PHOTOS,
        "country": "DE",
        # The country is asked for once, after the language. A device that had settings before
        # counts as decided (settings_format.py).
        "country_decided": False,
        "country_paused": [],
        "language": languages.source(),
        # The language is asked for once, at the first start.
        "language_decided": False,
        "time_zone": time_zone.DEFAULT,
        # Positions of photos leave the device only with consent: off until the user decides,
        # and asked once, when the first photo with a position wants a name.
        "place_names": False,
        "place_names_decided": False,
        "place_names_service": "",
        "pinned_photo": "",
    }


def _require(fits: bool) -> None:
    if not fits:
        raise ValueError


def _whole(value: Any, allowed: range | tuple[int, ...]) -> int:
    _require(isinstance(value, int) and not isinstance(value, bool) and value in allowed)
    return int(value)


def _switch(value: Any) -> bool:
    _require(isinstance(value, bool))
    return bool(value)


def _text(value: Any, limit: int, pattern: re.Pattern[str] | None = None) -> str:
    _require(isinstance(value, str) and len(value) <= limit)
    _require(not CONTROL_CHARACTERS.search(value))
    _require(pattern is None or pattern.fullmatch(value) is not None)
    return str(value)


def _word(value: Any, words: tuple[str, ...]) -> str:
    _require(isinstance(value, str) and value in words)
    return str(value)


def _country(value: Any) -> str:
    """Check the country of the frame: a code of ISO 3166 (countries.json), nothing made up."""
    _require(isinstance(value, str) and value in countries.codes())
    return str(value)


def _paused(value: Any) -> list[str]:
    """Check the plugins switched off for country or place: ids, each once, at most 64."""
    _require(isinstance(value, list) and len(value) <= PAUSED_MAX)
    _require(all(isinstance(name, str) and PLUGIN_ID.fullmatch(name) for name in value))
    _require(len(set(value)) == len(value))
    return list(value)


def _place(value: Any) -> dict[str, Any] | None:
    """Check the place of the frame: None, or a name with a position (four decimals)."""
    if value is None:
        return None
    try:
        name, given = value["name"], (value["lat"], value["lon"])
        # A number as text is taken (a file written by hand). True would count as 1.0.
        _require(not any(isinstance(part, bool) for part in given))
        latitude, longitude = float(given[0]), float(given[1])
    except (KeyError, TypeError, OverflowError) as error:  # Overflow: a whole number of 400 digits
        raise ValueError from error
    _require(math.isfinite(latitude) and math.isfinite(longitude))
    _require(abs(latitude) <= LATITUDE_MAX and abs(longitude) <= LONGITUDE_MAX)
    name = _text(name, NAME_MAX).strip()
    _require(name != "")
    return {"name": name, "lat": round(latitude, 4), "lon": round(longitude, 4)}


def _time_zone(value: Any) -> str:
    _require(time_zone.is_zone(value))
    return str(value)


def _held(value: Any) -> dict[str, Any] | None:
    """Check what the button of the full screen asked for: None, or `on` and `until` (Unix)."""
    if value is None:
        return None
    _require(isinstance(value, dict) and set(value) == {"on", "until"})
    _require(isinstance(value["until"], int) and not isinstance(value["until"], bool))
    return {"on": _switch(value["on"]), "until": value["until"]}


def _pinned_photo(value: Any) -> str:
    """Check the name of the pinned photo: '<internal|card>:<path below its directory>'."""
    _require(isinstance(value, str) and len(value) <= PINNED_MAX)
    # No character is refused: a file on a card may have any name, and JSON holds them all.
    _require(not value or value.startswith(PINNED_KINDS))
    return str(value)


CHECKS: dict[str, Check] = {
    "interval_s": lambda value: _whole(value, INTERVAL_S),
    "shuffle": _switch,
    "fit": lambda value: _word(value, FITS),
    "caption": _switch,
    "transition": _switch,
    "fullscreen": _switch,
    "fullscreen_zoom": _switch,
    "fullscreen_clock": _switch,
    "fullscreen_schedule": _switch,
    "fullscreen_from": lambda value: _text(value, 5, TIME_OF_DAY),
    "fullscreen_until": lambda value: _text(value, 5, TIME_OF_DAY),
    "fullscreen_held": _held,
    "rotation": lambda value: _whole(value, ROTATIONS),
    "brightness": lambda value: _whole(value, BRIGHTNESS),
    "night_enabled": _switch,
    "night_from": lambda value: _text(value, 5, TIME_OF_DAY),
    "night_until": lambda value: _text(value, 5, TIME_OF_DAY),
    "place": _place,
    "bar_side": lambda value: _word(value, SIDES),
    "main": lambda value: _text(value, MAIN_MAX),
    "country": _country,
    "country_decided": _switch,
    "country_paused": _paused,
    "language": lambda value: _word(value, languages.codes()),
    "language_decided": _switch,
    "time_zone": _time_zone,
    "place_names": _switch,
    "place_names_decided": _switch,
    "place_names_service": lambda value: _text(value, PLACE_SERVICE_MAX, PLACE_SERVICE),
    "pinned_photo": _pinned_photo,
}


def checked(key: str, value: Any) -> Any:
    """Return a core setting in its stored form. Raises ValueError if key or value do not fit."""
    if key not in CHECKS:
        raise ValueError(key)
    try:
        return CHECKS[key](value)
    except ValueError:
        raise ValueError(key) from None


def valid_core(values: Mapping[str, Any]) -> dict[str, Any]:
    """Return the valid core settings among `values`, each in its stored form.

    A value that fits but is not in that form (a position with more decimals, written by
    hand or by an older version) is kept and brought into it. Unknown keys and values that
    do not fit are dropped.
    """
    found = {}
    for key, value in values.items():
        try:
            found[key] = checked(key, value)
        except ValueError:  # noqa: PERF203 - a dozen keys, and each is checked once this way
            continue  # unknown or unusable (file edited by hand, older version): the default
    return found


def _dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def stored_core(path: Path) -> dict[str, Any]:
    """Return the valid core settings a settings file holds, without the defaults.

    For the few readers outside the running service (the Wi-Fi starter, the scripts).
    """
    return valid_core(_dict(files.read_json_object(path).get("core")))


class SettingsStore(DocumentStore):
    """`settings.json` in memory and on disk. `change` is the only way to alter it.

    The document holds in `core` only what was chosen, as the file does: a
    default that changes later, or a rotation corrected in the description of the device,
    reaches every device that never chose otherwise. `core` and `core_of` add the defaults.
    """

    def __init__(self, path: Path, window: WriteWindow, core_defaults: Mapping[str, Any]) -> None:
        """Create the store. The file is read on first use, the defaults fill what it lacks."""
        super().__init__(path, window, FILE_MODE, self._shaped)
        self._defaults = dict(core_defaults)

    def _shaped(self, document: Document) -> Document:
        """Return the document in the current format, its sections there, `core` valid."""
        document = settings_format.up_to_date(document)
        order = document.get("order")
        return {
            "format": settings_format.format_of(document),
            "core": valid_core(_dict(document.get("core"))),
            "plugins": _dict(document.get("plugins")),
            "order": [name for name in order if isinstance(name, str)]
            if isinstance(order, list)
            else [],
        }

    def core(self) -> dict[str, Any]:
        """Return the core settings: every key of `defaults`, every value valid."""
        return self.core_of(self.get())

    def core_of(self, document: Document) -> dict[str, Any]:
        """Return the core settings a document of this store stands for (as `core`)."""
        return {**self._defaults, **document["core"]}

    def change_core(
        self,
        values: Mapping[str, Any],
        follow: Follow | None = None,
        complete: Complete | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Set core settings. Returns the core (before, after).

        Raises ValueError naming the first key that is unknown or whose value does not fit.
        Nothing is stored then. A value that is set to what already holds is no change: a
        default stays a default until something else is chosen. `follow(before, after,
        document)` may change the document further in the same write (plugins.pausing).
        `complete(values, before)` returns the values to set, where they depend on what holds.
        """

        def choose(document: Document) -> None:
            holds = self.core_of(document)
            asked = values if complete is None else complete(values, holds)
            good = {key: checked(key, value) for key, value in asked.items()}
            chosen = {key: value for key, value in good.items() if holds[key] != value}
            document["core"].update(chosen)
            if follow is not None:
                follow(holds, self.core_of(document), document)

        old, new = self.change(choose)
        return self.core_of(old), self.core_of(new)
