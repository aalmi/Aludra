"""Checking a change a surface sends for a plugin: on or off, settings, permissions, place.

Every part is checked against the description of the plugin before anything is stored
(`PluginManager.configure`).
"""

from __future__ import annotations

from typing import Any

from . import values
from .declarations import PERMISSIONS
from .manifest import Manifest


def checked_allow(manifest: Manifest, given: Any) -> dict[str, bool]:
    """Return permissions as sent by a surface, checked: only those the plugin names."""
    named = {name for name in manifest.uses if name in PERMISSIONS}
    valid = isinstance(given, dict) and set(given) <= named
    if not valid or not all(isinstance(value, bool) for value in given.values()):
        raise values.InvalidValueError("allow")
    return dict(given)


def checked_change(manifest: Manifest, change: dict[str, Any]) -> dict[str, Any]:
    """Return a change of a surface in the form it is stored in, secrets apart (`secrets`).

    Raises values.InvalidValueError before anything is stored.
    """
    specs = {spec.key: spec for spec in manifest.settings}
    checked: dict[str, Any] = {"secrets": {}}
    if "enabled" in change:
        if not isinstance(change["enabled"], bool):
            raise values.InvalidValueError("enabled")
        checked["enabled"] = change["enabled"]
    if "settings" in change:
        given = change["settings"]
        if not isinstance(given, dict) or not set(given) <= set(specs):
            raise values.InvalidValueError("settings")
        good = {key: values.checked(specs[key], given[key]) for key in given}
        hidden = {key for key in good if specs[key].type == "secret"}
        checked["settings"] = {key: good[key] for key in good if key not in hidden}
        checked["secrets"] = {key: good[key] for key in hidden}
    if "allow" in change:
        checked["allow"] = checked_allow(manifest, change["allow"])
    if "position" in change:
        position = change["position"]
        if isinstance(position, bool) or not isinstance(position, int):
            raise values.InvalidValueError("position")
        checked["position"] = position
    return checked
