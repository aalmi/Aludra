"""The country of the frame in API version 2.

The fields of `context` about it, `GET /api/v2/countries`, the preview of a change of country,
and what switching a plugin has to do with it.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from .. import countries, languages
from ..document_store import Document
from ..plugins import pausing
from ..plugins.availability import misfit
from ..plugins.catalog import CatalogEntry
from ..server.http import NOT_FOUND, Request, Route, route

if TYPE_CHECKING:
    from ..app import App

NOT_HERE = "Dieses Widget läuft hier nicht."


def _paused(catalog: Mapping[str, CatalogEntry], core: Mapping[str, Any]) -> list[dict[str, str]]:
    """Return the plugins the service switched off for country or place, with the reason."""
    found = []
    for identifier in core[pausing.PAUSED]:
        entry = catalog.get(identifier)
        manifest = entry.manifest if entry else None
        reason = misfit(manifest, core["country"], core["place"]) if manifest else None
        if manifest is not None and reason is not None:
            name = languages.localized(manifest.name, core["language"])
            found.append({"id": identifier, "name": name, "reason": reason})
    return found


def context_fields(catalog: Mapping[str, CatalogEntry], core: Mapping[str, Any]) -> dict[str, Any]:
    """Return what `context` says about the country beyond its code."""
    return {
        "country_ask": not core["country_decided"],
        "country_name": countries.name(core["country"], core["language"]),
        "country_paused": _paused(catalog, core),
    }


def runs_here(app: App, identifier: str) -> bool:
    """Tell whether a plugin may be switched on where the frame stands (unknown ones may try)."""
    entry = app.plugins.catalog.get(identifier)
    if entry is None or entry.manifest is None:
        return True  # the manager answers for them: unknown or faulty
    core = app.settings.core()
    return misfit(entry.manifest, core["country"], core["place"]) is None


def forget_switched(app: App, identifier: str) -> None:
    """Forget a paused plugin the user has switched by hand: it does not come back by itself."""
    paused = app.settings.core()[pausing.PAUSED]
    if identifier in paused:
        app.settings.change_core({pausing.PAUSED: pausing.forgotten(paused, identifier)})


def get_countries(request: Request) -> None:
    """GET /api/v2/countries: the countries for the page "Land und Region" and the question."""
    app = request.app
    core = app.settings.core()
    language = core["language"]
    manifests = [entry.manifest for entry in app.plugins.catalog.values() if entry.manifest]
    chosen = app.settings.get()["core"]  # what the user set, without the defaults
    request.send_json(
        {
            "current": core["country"],
            "suggested": countries.suggested(chosen, language),
            "offered": countries.offered(manifests, language),
            "all": countries.listed(countries.codes(), language),
        }
    )


def _switched(
    app: App, order: list[str], before: Document, after: Document
) -> list[dict[str, str]]:
    """Return the plugins on in `after` but not in `before`, in the given order."""
    language = app.settings.core_of(before)["language"]
    found = []
    for identifier in order:
        entry = app.plugins.catalog[identifier]
        if entry.manifest is None:
            continue
        if pausing.is_on(after, identifier) and not pausing.is_on(before, identifier):
            name = languages.localized(entry.manifest.name, language)
            found.append({"id": identifier, "name": name})
    return found


def get_country_effect(request: Request, code: str) -> None:
    """GET /api/v2/countries/<code>/effect: what a change to this country would switch.

    The rule of plugins.pausing runs on a copy of the settings. Nothing is stored.
    """
    if code not in countries.codes():
        request.send_error_json(404, "not_found", NOT_FOUND)
        return
    app = request.app
    now = app.settings.get()  # a copy
    trial = copy.deepcopy(now)
    before = app.settings.core_of(now)
    pausing.follow(app.plugins.catalog, before, {**before, "country": code}, trial)
    order = app.plugins.order()
    request.send_json(
        {
            "country": code,
            "would_pause": _switched(app, order, trial, now),
            "would_return": _switched(app, order, now, trial),
        }
    )


ROUTES: list[Route] = [
    route("GET", r"/api/v2/countries", get_countries),
    route("GET", r"/api/v2/countries/([^/]+)/effect", get_country_effect),
]
