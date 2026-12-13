"""The layout version of `settings.json`, and what a device keeps when a default changes.

`settings.json` stores only what the user chose. Everything else is a default. When a default
changes, a device that relied on the old one would change with it. The file therefore names
its `format`. A file of an older format is brought up to date once, when it is read, and
stored in the new format with the next change. A file without `format` is of format 1 (written
before 2026.11.0, by hand, or the first `build/initial-settings.json`).

Format 2: the news plugin presets no source any more (before, it asked all of them). Until its
list of sources a device that had the plugin kept its switches on here. The plugin has no such
switches any more (it asks for its sources in one setting, `sources`), so the step that wrote
them is gone and the number only stands for the history of the file.

Format 3: the frame asks once for its country. A device that was set up before keeps its country
without being asked: its country counts as decided. Set up means its core holds a choice (at least
the language is chosen at the first start). A file without one is a new device and is asked: none
at all, an empty one, or the `build/initial-settings.json` of format 2 that an own build with a
reused base system still carries (only plugins switched on, the core empty).
"""

from __future__ import annotations

from typing import Any

FORMAT = 3
COUNTRY_DECIDED = "country_decided"


def format_of(document: dict[str, Any]) -> int:
    """Return the format a document was written in (1 without the field)."""
    found = document.get("format")
    return found if isinstance(found, int) and not isinstance(found, bool) else 1


def _keep_country(document: dict[str, Any]) -> dict[str, Any]:
    """Format 3: a device that was set up keeps its country, nobody asks for it."""
    core = document.get("core")
    if not isinstance(core, dict) or not core:
        return document
    return {**document, "core": {**core, COUNTRY_DECIDED: True}}


def up_to_date(document: dict[str, Any]) -> dict[str, Any]:
    """Return the document in the current format. A newer one is left as it is."""
    found = format_of(document)
    if found >= FORMAT:
        return document
    return {**_keep_country(document), "format": FORMAT}
