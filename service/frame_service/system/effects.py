"""What a changed setting does to the device."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .screen import Screen
from .time_zone import TimeZone


class SettingsEffects:
    """Applies the brightness and the time zone after a change by a user.

    Nothing else needs a push: the display reads rotation and the rest from the state.
    """

    def __init__(self, screen: Screen, zone: TimeZone) -> None:
        """Create the effects for the given screen and time zone."""
        self._screen = screen
        self._zone = zone

    def apply(self, old: Mapping[str, Any], new: Mapping[str, Any]) -> None:
        """Compare the core settings before and after and act on what differs."""
        if new["brightness"] != old["brightness"]:
            self._screen.follow_brightness()
        if new["time_zone"] != old["time_zone"]:
            self._zone.apply(new["time_zone"])
