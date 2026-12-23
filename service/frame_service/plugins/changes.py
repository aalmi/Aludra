"""Checking a change a surface sends for a plugin: on or off, settings, permissions, place.

Every part is checked against the description of the plugin before anything is stored
(`PluginManager.configure`).
"""

from __future__ import annotations

from typing import Any

from . import hidden, values
from .declarations import PERMISSIONS
from .manifest import Manifest


def checked_allow(manifest: Manifest, given: Any) -> dict[str, bool]:
    """Return permissions as sent by a surface, checked: only those the plugin names."""
    named = {name for name in manifest.uses if name in PERMISSIONS}
    valid = isinstance(given, dict) and set(given) <= named
    if not valid or not all(isinstance(value, bool) for value in given.values()):
        raise values.InvalidValueError("allow")
    return dict(given)


def checked_change(
    manifest: Manifest, change: dict[str, Any], current: dict[str, Any]
) -> dict[str, Any]:
    """Return a change of a surface in the form it is stored in, secrets apart (`secrets`).

    `current` are the values that hold: a surface names a stored address by its handle
    (hidden.py). Raises values.InvalidValueError before anything is stored.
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
        good = {
            key: values.checked(
                specs[key], hidden.restored(specs[key], given[key], current.get(key))
            )
            for key in given
        }
        secret = {key for key in good if hidden.is_hidden(specs[key])}
        checked["settings"] = {key: good[key] for key in good if key not in secret}
        checked["secrets"] = {key: good[key] for key in secret}
    if "allow" in change:
        checked["allow"] = checked_allow(manifest, change["allow"])
    if "position" in change:
        position = change["position"]
        if isinstance(position, bool) or not isinstance(position, int):
            raise values.InvalidValueError("position")
        checked["position"] = position
    return checked


def current(manifest: Manifest, chosen: dict[str, Any], secrets: dict[str, Any]) -> dict[str, Any]:
    """Return the values of all settings of a plugin from the plugin sections of both files."""
    own = chosen.get(manifest.id)
    settings = own.get("settings") if isinstance(own, dict) else None
    merged = hidden.held(manifest.settings, settings, secrets.get(manifest.id, {}))
    return values.complete(manifest, merged)


def checked_changes(
    manifests: dict[str, Manifest],
    changes: dict[str, dict[str, Any]],
    chosen: dict[str, Any],
    stored: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Return the checked changes of several plugins and put their secrets into `stored`.

    `chosen` is the section of the plugins in the settings, `stored` the one in the secret
    store, being changed: handles are read with what holds at that moment. All are checked
    before the first secret is put there. `moved` names the settings that now lie there.
    """
    checked = {
        name: checked_change(manifests[name], change, current(manifests[name], chosen, stored))
        for name, change in changes.items()
    }
    for name, change in checked.items():
        found = change.pop("secrets")
        change["moved"] = set(found)
        own = stored.get(name, {})
        for key in change.get("settings", {}):
            if hidden.holds_address(own.get(key)):
                del own[key]  # no secret any more: it must not come back should it become one
        if found:
            stored.setdefault(name, {}).update(found)
    return checked
