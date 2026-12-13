"""The context of the frame: where it stands and which language it speaks.

Plugins get the parts of it they name in `uses`. All of it comes from the core settings.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from . import languages


def night_of(core: Mapping[str, Any]) -> dict[str, Any]:
    """Return the night rest as plugins see it: whether it is on, and from when until when."""
    return {
        "enabled": core["night_enabled"],
        "from": core["night_from"],
        "until": core["night_until"],
    }


def place_names_of(core: Mapping[str, Any]) -> dict[str, Any]:
    """Return whether the place names of photos are looked up and where: `enabled`, `service`."""
    looked_up = core["place_names"] and core["place_names_decided"]
    return {"enabled": looked_up, "service": core["place_names_service"]}


def language_of(core: Mapping[str, Any]) -> dict[str, Any]:
    """Return what the surfaces need to offer the languages: `ask` and `available`."""
    return {"ask": not core["language_decided"], "available": list(languages.shipped())}


def context_of(core: Mapping[str, Any]) -> dict[str, Any]:
    """Return the whole context from the core settings."""
    place = core["place"]
    return {
        "place": dict(place) if place else None,
        "country": core["country"],
        "language": core["language"],
        "night": night_of(core),
    }
