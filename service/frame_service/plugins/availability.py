"""Whether a plugin runs where the frame stands, from its `regions` and `area`.

The service decides it, the surfaces only show it. A plugin runs `local` when
its `regions` name the country of the frame, `worldwide` when it names no countries, and
`elsewhere` when the country or the place does not fit. A plugin that runs `elsewhere` cannot be
switched on (`not_available_here`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .manifest import Manifest

LOCAL = "local"
WORLDWIDE = "worldwide"
ELSEWHERE = "elsewhere"
# Why a plugin runs elsewhere: the country does not fit, or the place is outside the area.
COUNTRY = "country"
AREA = "area"


def in_area(area: tuple[float, float, float, float], latitude: float, longitude: float) -> bool:
    """Tell whether a position lies in the area (south, west, north, east), its edges included.

    West greater than east is an area across the date line.
    """
    south, west, north, east = area
    if not south <= latitude <= north:
        return False
    if west <= east:
        return west <= longitude <= east
    return longitude >= west or longitude <= east


def misfit(manifest: Manifest, country: str, place: Mapping[str, Any] | None) -> str | None:
    """Return why the plugin does not run here (`country` or `area`), None if it does.

    The country is looked at first: a plugin for another country does not run here wherever the
    place is. Without a place only the country counts.
    """
    if manifest.regions and country not in manifest.regions:
        return COUNTRY
    if manifest.area is None or place is None:
        return None
    return None if in_area(manifest.area, place["lat"], place["lon"]) else AREA


def availability(manifest: Manifest, country: str, place: Mapping[str, Any] | None) -> str:
    """Return whether the plugin runs here: `local`, `worldwide` or `elsewhere`."""
    if misfit(manifest, country, place) is not None:
        return ELSEWHERE
    return LOCAL if manifest.regions else WORLDWIDE
