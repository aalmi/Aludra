"""Plugins the service switches off when the frame moves to where they do not run, and back.

When country or place change, every plugin that is on and runs `elsewhere` afterwards is
switched off and remembered in `country_paused`. Its settings stay. Every remembered plugin that
runs again is switched on and forgotten. A plugin the user switches by hand is forgotten too and
does not come back by itself. All of it happens in the same write as the change of
country or place (`SettingsStore.change_core`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..document_store import Document
from ..settings import MAIN_PHOTOS, PAUSED_MAX
from .availability import misfit
from .catalog import CatalogEntry

PAUSED = "country_paused"


def _set_core(document: Document, key: str, value: Any, default: Any) -> None:
    """Store a core setting, or leave it out where it is the default (as change_core does)."""
    if value == default:
        document["core"].pop(key, None)
    else:
        document["core"][key] = value


def _switch(document: Document, identifier: str, enabled: bool) -> None:
    chosen = document["plugins"].get(identifier)
    if not isinstance(chosen, dict):
        chosen = document["plugins"][identifier] = {}
    chosen["enabled"] = enabled


def is_on(document: Document, identifier: str) -> bool:
    """Tell whether the user has switched the plugin on in this document."""
    chosen = document["plugins"].get(identifier)
    return isinstance(chosen, dict) and chosen.get("enabled") is True


def follow(
    catalog: Mapping[str, CatalogEntry],
    before: dict[str, Any],
    after: dict[str, Any],
    document: Document,
) -> None:
    """Pause and bring back plugins after a change of the core from `before` to `after`.

    Nothing happens unless country or place changed. A paused plugin that fills the large area
    gives it back to the photos.
    """
    if (before["country"], before["place"]) == (after["country"], after["place"]):
        return
    paused = [name for name in after[PAUSED] if name in catalog]
    main = after["main"]
    for identifier, entry in catalog.items():
        if entry.manifest is None:
            continue
        runs = misfit(entry.manifest, after["country"], after["place"]) is None
        if not runs and is_on(document, identifier):
            _switch(document, identifier, False)
            # Remembered and on at once (a file written by hand): remembered once, not twice.
            paused = [*forgotten(paused, identifier), identifier]
            main = MAIN_PHOTOS if main == identifier else main
        elif runs and identifier in paused:
            _switch(document, identifier, True)
            paused.remove(identifier)
    # Beyond the limit the oldest are forgotten: they stay off, but do not come back by themselves.
    _set_core(document, PAUSED, paused[-PAUSED_MAX:], [])
    _set_core(document, "main", main, MAIN_PHOTOS)


def forgotten(paused: list[str], identifier: str) -> list[str]:
    """Return the paused plugins without one the user switched by hand."""
    return [name for name in paused if name != identifier]
