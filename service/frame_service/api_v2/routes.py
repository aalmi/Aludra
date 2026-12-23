"""The routes of API version 2 (overview: docs/architecture.md)."""

from __future__ import annotations

import functools
import time
from pathlib import Path
from typing import Any, Callable

from .. import fullscreen, journal, net
from ..plugins import pausing
from ..plugins.catalog import CatalogEntry
from ..plugins.errors import SearchBusyError, SearchError, UnknownPluginError
from ..plugins.values import InvalidValueError
from ..server.http import DISPLAY, LOCAL_ONLY, NOT_FOUND, Request, Route, route
from . import (
    about,
    country,
    entry_check,
    pairing_routes,
    photo_admin,
    photo_routes,
    photo_upload,
    plugin_description,
    system_routes,
    update_routes,
)
from . import settings as view
from .places import search_places

QUERY_MAX = 80
QUERY_MIN = 2
# Not 409: the native display (XMLHttpRequest of Qt) gets no body of an answer 409 or 410.
UNPROCESSABLE = 422
INVALID = "Diese Angabe passt nicht."
UNKNOWN_PLUGIN = "Dieses Widget gibt es nicht."
SOURCE_DOWN = "Die Suche braucht eine Internetverbindung."
UNKNOWN_ACTION = "Diese Aktion kennt Aludra nicht."
FILE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".json": "application/json",
    ".txt": "text/plain",
}


def state_for(request: Request) -> dict[str, Any]:
    """Return the state as the asker may see it."""
    return request.app.state.current(display=request.caller.is_display)


def get_state(request: Request) -> None:
    """GET /api/v2/state: the whole state, or 304 if `since` is still the revision."""
    if request.caller.is_display:
        request.app.display.pulse()  # the display on the device proves that it is alive
    since = request.query("since", 20)
    if since and request.app.state.unchanged(since):
        request.send_empty(304)
        return
    state = state_for(request)
    if since == str(state["revision"]):
        request.send_empty(304)
        return
    request.send_json(state)


def post_settings(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/settings: change core settings. Answers with the new state."""
    app = request.app
    try:
        core = view.accepted(body, set(app.plugins.catalog))
    except view.InvalidSettingError as error:
        request.send_error_json(400, "invalid_setting", f"{INVALID} ({error.key})", key=error.key)
        return
    # Brightness and time zone follow (App._settings_changed). Plugins that no longer run
    # where the frame stands are switched off in the same write, and back on (plugins.pausing).
    follow = functools.partial(pausing.follow, app.plugins.catalog)
    app.settings.change_core(core, follow, functools.partial(fullscreen.chosen, at=time.time()))
    request.send_json(state_for(request))


PLUGIN_CHANGES = ("enabled", "settings", "allow", "position")


def post_plugin(request: Request, identifier: str, body: dict[str, Any]) -> None:
    """POST /api/v2/plugins/<id>: switch, set up or move a plugin. Answers with the state."""
    unknown = sorted(set(body) - set(PLUGIN_CHANGES))
    if unknown:
        # Not swallowed: the sender would take "200" for "changed".
        request.send_error_json(
            400, "invalid_setting", f"{INVALID} ({unknown[0][:40]})", key=unknown[0][:40]
        )
        return
    change: dict[str, Any] = dict(body)
    if change.get("enabled") is True and not country.runs_here(request.app, identifier):
        request.send_error_json(UNPROCESSABLE, "not_available_here", country.NOT_HERE)
        return
    try:
        request.app.plugins.configure({identifier: change})
    except UnknownPluginError:
        request.send_error_json(404, "unknown_plugin", UNKNOWN_PLUGIN)
        return
    except InvalidValueError as error:
        entry_check.send_invalid(request, error)
        return
    if "enabled" in change:
        country.forget_switched(request.app, identifier)
    request.send_json(state_for(request))


def get_plugin_file(request: Request, identifier: str, name: str) -> None:
    """GET /api/v2/plugins/<id>/files/<name>: a file the data part of the plugin stored."""
    entry = request.app.plugins.catalog.get(identifier)
    if _reveals(entry) and not request.caller.is_display:
        request.send_error_json(403, "local_only", LOCAL_ONLY)
        return
    path = request.app.plugins.file(identifier, name)
    if path is None:
        request.send_error_json(404, "not_found", NOT_FOUND)
        return
    content_type = FILE_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")
    request.send_file(path, content_type, cache="max-age=86400")


def _reveals(entry: CatalogEntry | None) -> bool:
    return entry is not None and entry.manifest is not None and bool(entry.manifest.reveals)


def get_plugin_description(request: Request, identifier: str) -> None:
    """GET /api/v2/plugins/<id>/describe: the checked description with the settings schema."""
    try:
        plugin = request.app.plugins.view(identifier)
    except UnknownPluginError:
        request.send_error_json(404, "unknown_plugin", UNKNOWN_PLUGIN)
        return
    manifest = plugin.entry.manifest
    if manifest is None:
        request.send_error_json(UNPROCESSABLE, "faulty_plugin", str(plugin.state.message))
        return
    request.send_json(plugin_description.described(manifest))


def _browses(request: Request, identifier: str) -> bool:
    """Tell whether the `search` setting asked for makes suggestions before anything is typed."""
    try:
        manifest = request.app.plugins.view(identifier).entry.manifest
    except UnknownPluginError:
        return False
    key = request.query("key", 40)
    settings = manifest.settings if manifest else ()
    return any(spec.key == key and spec.type == "search" and spec.browse for spec in settings)


def get_plugin_search(request: Request, identifier: str) -> None:
    """GET /api/v2/plugins/<id>/search?key=&q=: matches for a `search` setting."""
    query = request.query("q", QUERY_MAX)
    if len(query) < QUERY_MIN and not (query == "" and _browses(request, identifier)):
        request.send_json({"results": []})
        return
    try:
        results = request.app.plugins.search(identifier, request.query("key", 40), query)
    except UnknownPluginError:
        request.send_error_json(404, "unknown_plugin", UNKNOWN_PLUGIN)
    except SearchBusyError:
        request.send_error_json(503, "busy", None)
    except SearchError as error:
        if error.setup:
            manifest = request.app.plugins.view(identifier).entry.manifest
            language = request.app.settings.core()["language"]
            setup = manifest.sentence(error.setup, language) if manifest else error.setup
            request.send_error_json(UNPROCESSABLE, "setup", setup)
        else:
            journal.note(f"search of plugin {identifier}", error)
            request.send_error_json(502, "source_unavailable", SOURCE_DOWN)
    else:
        request.send_json({"results": results})


def get_places(request: Request) -> None:
    """GET /api/v2/places?q=: places for a `place` setting and for the place of the frame."""
    query = request.query("q", QUERY_MAX)
    if len(query) < QUERY_MIN:
        request.send_json({"results": []})
        return
    try:
        results = search_places(request.app, query)
    except net.FETCH_ERRORS as error:
        journal.note("place search", error)
        request.send_error_json(502, "source_unavailable", SOURCE_DOWN)
        return
    request.send_json({"results": results})


def post_slideshow(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/slideshow: `{"pinned": "<id>" | null}`. Answers with the state."""
    app = request.app
    if "pinned" not in body:  # only an explicit null unpins
        request.send_error_json(400, "bad_request", INVALID)
        return
    wanted = body["pinned"]
    photo = app.photos.library.find(wanted) if isinstance(wanted, str) else None
    if wanted is not None and photo is None:
        request.send_error_json(404, "unknown_photo", NOT_FOUND)
        return
    app.settings.change_core({"pinned_photo": app.photos.library.name(photo) if photo else ""})
    request.send_json(state_for(request))


def post_device(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/device: `{"action": ...}`, one of the names below."""
    app = request.app
    actions: dict[str, Callable[[], object]] = {
        "restart": app.restart,
        "shutdown": app.shutdown,
        "wake": app.screen.wake,
        "sleep": app.screen.sleep,
        "diagnosis": app.diagnosis.start,
    }
    action = actions.get(str(body.get("action")))
    if action is None:
        request.send_error_json(400, "unknown_action", UNKNOWN_ACTION)
        return
    action()
    app.state.touch()
    request.send_json({"ok": True})


def post_display(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/display: the display on the device reports what it shows."""
    app = request.app
    detail, photo = body.get("detail"), body.get("photo")
    known = detail is None or (isinstance(detail, str) and detail in app.plugins.catalog)
    failed = body.get("failed", {})
    usable_failure = "failed" not in body or app.plugins.is_display_failure(failed)
    if not known or not (photo is None or isinstance(photo, str)) or not usable_failure:
        request.send_error_json(400, "bad_request", INVALID)
        return
    if "failed" in body:
        app.plugins.note_display_failure(failed["plugin"], failed["reason"])
    if "detail" in body:
        app.presence.note_detail(detail)
    if "photo" in body:
        found = app.photos.library.find(photo) if photo else None
        app.presence.note_photo(app.photos.library.photo_id(found) if found else None)
        if found:
            app.start_duration.note_photo_shown()  # the first photo ends the start
    request.send_json({"ok": True})


def get_events(request: Request) -> None:
    """GET /api/v2/events: the event stream (`state`, `shutdown`)."""
    hub = request.app.events
    caller = request.caller
    hub.stream(request, request.app.state.touch, caller.is_display, caller.device)


ID = r"([a-z][a-z0-9_]{1,30})"
ROUTES: list[Route] = [
    route("GET", r"/api/v2/state", get_state),
    route("GET", r"/api/v2/events", get_events),
    route("GET", r"/api/v2/places", get_places),
    route("GET", rf"/api/v2/plugins/{ID}/files/([^/]+)", get_plugin_file),
    route("GET", rf"/api/v2/plugins/{ID}/describe", get_plugin_description),
    route("GET", rf"/api/v2/plugins/{ID}/search", get_plugin_search),
    route("POST", r"/api/v2/settings", post_settings, json=True),
    route("POST", rf"/api/v2/plugins/{ID}", post_plugin, json=True),
    route("POST", r"/api/v2/slideshow", post_slideshow, json=True),
    route("POST", r"/api/v2/device", post_device, json=True),
    route("POST", r"/api/v2/display", post_display, json=True, access=DISPLAY),
    *about.ROUTES,
    *country.ROUTES,
    *pairing_routes.ROUTES,
    *photo_admin.ROUTES,
    *photo_routes.ROUTES,
    *photo_upload.ROUTES,
    *entry_check.ROUTES,
    *system_routes.ROUTES,
    *update_routes.ROUTES,
]
