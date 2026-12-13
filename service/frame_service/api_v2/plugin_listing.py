"""What the list of widgets shows of a plugin, computed by the service.

Subtitle, symbol, group, whether it runs here, where it runs and what it brings, and its
sources: everything for a row, so that neither surface waits for `describe` or works out
itself whether a plugin fits the frame.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .. import countries, languages
from ..plugins import availability as fit
from ..plugins.listing import DEFAULT_CATEGORY
from ..plugins.manifest import Manifest

WORLDWIDE_SCOPE = "worldwide"
COUNTRIES_SCOPE = "countries"
AREA_SCOPE = "area"


def _scope(manifest: Manifest) -> str:
    """Return how far the plugin reaches: an area is narrower than countries."""
    if manifest.area is not None:
        return AREA_SCOPE
    return COUNTRIES_SCOPE if manifest.regions else WORLDWIDE_SCOPE


def coverage(manifest: Manifest, frame: Mapping[str, Any]) -> dict[str, Any]:
    """Return `coverage` of a plugin: where it runs, the languages of its content, the fit."""
    language = frame["language"]
    misfit = fit.misfit(manifest, frame["country"], frame["place"])
    note = languages.localized(manifest.coverage, language) if manifest.coverage else None
    return {
        "scope": _scope(manifest),
        "countries": [
            {"code": code, "name": countries.name(code, language)} for code in manifest.regions
        ],
        "languages": [
            {"code": code, "name": languages.name_of(code, language)}
            for code in manifest.content_languages
        ],
        "note": note,
        "fits": misfit is None,
        "misfit": misfit,
    }


def _sources(manifest: Manifest) -> list[str]:
    """Return the sources the credits name, each once, in their order."""
    return list(dict.fromkeys(credit["source"] for credit in manifest.credits))


def listing(manifest: Manifest | None, frame: Mapping[str, Any]) -> dict[str, Any]:
    """Return the fields of the list for a plugin. A faulty description counts as worldwide."""
    if manifest is None:
        return {
            "summary": "",
            "icon": None,
            "category": DEFAULT_CATEGORY,
            "availability": fit.WORLDWIDE,
            "coverage": {
                "scope": WORLDWIDE_SCOPE,
                "countries": [],
                "languages": [],
                "note": None,
                "fits": True,
                "misfit": None,
            },
            "sources": [],
        }
    summary = manifest.summary
    return {
        "summary": languages.localized(summary, frame["language"]) if summary else "",
        "icon": dict(manifest.icon) if manifest.icon else None,
        "category": manifest.category,
        "availability": fit.availability(manifest, frame["country"], frame["place"]),
        "coverage": coverage(manifest, frame),
        "sources": _sources(manifest),
    }
