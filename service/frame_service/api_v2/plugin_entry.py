"""One plugin in the form of the state of API version 2."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .. import languages
from ..plugins.manager import PluginView
from ..plugins.values import public
from ..plugins.worker import ERROR, SETUP
from .plugin_listing import listing


def _fault(plugin: PluginView) -> str | None:
    """Return which part of a plugin with status `error` is at fault, None for any other."""
    if plugin.state.status != ERROR:
        return None
    if plugin.entry.manifest is None:
        return "description"
    return "display" if plugin.display_failure else "data"


def _message(plugin: PluginView, language: str) -> str | None:
    """Return the sentence to the status of a plugin in the language of the frame."""
    message, manifest = plugin.state.message, plugin.entry.manifest
    if plugin.state.status == SETUP and manifest and message:
        return manifest.sentence(message, language)
    return message


def _links(plugin: PluginView) -> list[dict[str, Any]] | None:
    """Return the links to what a plugin shows, None if it offers none or is switched off."""
    links = plugin.state.links
    return list(links) if plugin.enabled and links is not None else None


def plugin_entry(plugin: PluginView, frame: Mapping[str, Any]) -> dict[str, Any]:
    """Return one plugin in the form of the state, as the display on the device gets it.

    `frame` is the context of the frame: its language, country and place.
    """
    manifest, language = plugin.entry.manifest, frame["language"]
    name = languages.localized(manifest.name, language) if manifest else plugin.entry.id
    return {
        "id": plugin.entry.id,
        "name": name,
        "version": manifest.version if manifest else None,
        "origin": plugin.entry.origin,
        "enabled": plugin.enabled,
        "has_detail": bool(manifest and manifest.detail),
        "path": str(plugin.entry.directory),
        "status": plugin.state.status,
        "updated": plugin.state.updated,
        "message": _message(plugin, language),
        "fault": _fault(plugin),
        "settings": public(manifest, plugin.settings) if manifest else {},
        "uses": list(manifest.uses) if manifest else [],
        "allow": plugin.allow,
        "local_only": plugin.local_only,
        "display_failure": plugin.display_failure,
        "data": plugin.state.data if plugin.enabled else None,
        "links": _links(plugin),
        **listing(manifest, frame),
    }
