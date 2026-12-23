"""What the mock service answers for the settings: descriptions, searches, clock, pairing.

Part of display/tests/mock_service.py, contract docs/architecture.md. Everything is invented.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from display.tests import (
    mock_checks,
    mock_entry_check,
    mock_fullscreen,
    mock_pairing,
    mock_update,
    mock_values,
    mock_views,
    mock_wifi,
)
from display.tests.mock_checks import error
from service.frame_service import languages
from service.frame_service.api_v2 import about as about_page

REPO = Path(__file__).resolve().parents[2]
ABOUT_TEXTS = REPO / "service/frame_service/about"
# Where a setting of POST /api/v2/settings lies in the state: section, then the keys below it.
SETTINGS: dict[str, tuple[str, ...]] = {
    "interval_s": ("slideshow", "interval_s"),
    "shuffle": ("slideshow", "shuffle"),
    "fit": ("slideshow", "fit"),
    "caption": ("slideshow", "caption"),
    "transition": ("slideshow", "transition"),
    "fullscreen": ("slideshow", "fullscreen"),
    "fullscreen_zoom": ("slideshow", "fullscreen_zoom"),
    "fullscreen_clock": ("slideshow", "fullscreen_clock"),
    "fullscreen_schedule": ("slideshow", "fullscreen_schedule", "enabled"),
    "fullscreen_from": ("slideshow", "fullscreen_schedule", "from"),
    "fullscreen_until": ("slideshow", "fullscreen_schedule", "until"),
    "fullscreen_now": ("slideshow", "fullscreen_held"),  # see mock_fullscreen
    "bar_side": ("layout", "bar_side"),
    "main": ("layout", "main"),
    "brightness": ("device", "brightness"),
    "rotation": ("device", "rotation"),
    "night_enabled": ("device", "night_rest", "enabled"),
    "night_from": ("device", "night_rest", "from"),
    "night_until": ("device", "night_rest", "until"),
    "place": ("context", "place"),
    "place_names": ("slideshow", "place_names", "enabled"),
    "place_names_service": ("slideshow", "place_names", "service"),
    "country": ("context", "country"),
    "language": ("context", "language"),
    "time_zone": ("device", "time_zone"),
}
LANGUAGES = list(languages.shipped())  # as the state lists them (`language.available`)
# A few of the zones the service offers (GET /api/v2/time-zones), from three regions.
TIME_ZONES = ["America/Argentina/Buenos_Aires", "America/New_York", "Asia/Tokyo", "Europe/Berlin"]
# Berlin with five decimals, as the real search delivers them. The state holds four (52.52, 13.405).
PLACES = [
    {"name": "Berlin", "region": "Berlin, Deutschland", "lat": 52.52004, "lon": 13.40498},
    {"name": "Bern", "region": "Bern, Schweiz", "lat": 46.948, "lon": 7.447},
    {"name": "Bergen", "region": "Vestland, Norwegen", "lat": 60.393, "lon": 5.324},
    {"name": "Bergamo", "region": "Lombardei, Italien", "lat": 45.698, "lon": 9.677},
]
# Searches that end in the two errors of a search.
QUERY_WITHOUT_HITS, QUERY_SETUP, QUERY_SOURCE_DOWN = "xyz", "setup", "offline"
SETUP_SENTENCE = "Bitte zuerst den Zugangsschlüssel eintragen."
SOURCE_DOWN_SENTENCE = "Die Suche braucht eine Internetverbindung."
# What the data part of the test plugin `suggesting` suggests (display/tests/plugins/suggesting).
SUGGESTIONS = [
    {"value": "north", "label": "Nordblatt", "note": "Deutsch, für Deutschland"},
    {"value": "coast", "label": "Küstenbote", "note": "Deutsch, nur privater Gebrauch"},
    {"value": "world", "label": "World Courier", "note": "Englisch"},
]
Answer = tuple[int, Any]
# What the user may allow a plugin, and what a plugin of the user is not allowed until asked.
PERMISSIONS = ("photos", "current_photo", "attention", "slideshow")
ASKED_FIRST = ("photos", "current_photo")
OK: Answer = (200, {"ok": True})
NOT_FOUND: Answer = (404, {"error": {"code": "not_found", "message": "Das gibt es hier nicht."}})


def plugin_directory(plugin_id: str) -> Path:
    """Return where a plugin lies: with the shipped ones, otherwise with the test plugins."""
    shipped = REPO / "plugins" / plugin_id
    return shipped if shipped.is_dir() else REPO / "display/tests/plugins" / plugin_id


def manifest(plugin_id: str) -> dict[str, Any] | None:
    """Return the content of a plugin's plugin.json, or None if it has none."""
    path = plugin_directory(plugin_id) / "plugin.json"
    if not path.is_file():
        return None
    content: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return content


def declared(plugin_id: str) -> dict[str, Any]:
    """Return `uses`, `allow` and `local_only` of a plugin's state entry, as the service forms them.

    The bundled plugins are allowed everything they name. The test plugins stand for plugins
    of the user, which have to be given the photos first.
    """
    raw = manifest(plugin_id) or {}
    uses = list(raw.get("uses", []))
    bundled = (REPO / "plugins" / plugin_id).is_dir()
    allow = {name: bundled or name not in ASKED_FIRST for name in uses if name in PERMISSIONS}
    return {"uses": uses, "allow": allow, "local_only": bool(raw.get("reveals"))}


def _texts(value: Any) -> dict[str, str]:
    if value is None:
        return {}
    return {"de": value} if isinstance(value, str) else dict(value)


def _described_setting(raw: dict[str, Any], reveals: list[str]) -> dict[str, Any]:
    options = [
        option if isinstance(option, dict) else {"value": option, "label": {"de": option}}
        for option in raw.get("options", [])
    ]
    fields = raw.get("fields") if raw["type"] == "list" else None
    return {
        "key": raw["key"],
        "type": raw["type"],
        "label": _texts(raw.get("label", raw["key"])),
        "hint": _texts(raw.get("hint")),
        "default": None if raw["type"] == "secret" else mock_values.default_of(raw),
        "options": options if raw["type"] == "choice" else None,
        "min": raw.get("min") if raw["type"] == "number" else None,
        "max": raw.get("max") if raw["type"] in ("number", "search", "list") else None,
        "pattern": raw.get("pattern"),
        "display_only": raw.get("display_only") is True,
        "year": raw.get("year", True) if raw["type"] == "date" else None,
        "fields": [_described_setting(field, []) for field in fields] if fields else None,
        "item": raw.get("item", "{" + fields[0]["key"] + "}") if fields else None,
        "reveals": raw["key"] in reveals,
        "browse": raw["type"] == "search" and raw.get("browse") is True,
        "show_value": raw["type"] == "search" and raw.get("show_value") is True,
        "check": raw["type"] == "list" and raw.get("check") is True,
        "secret": raw["type"] == "url" and raw.get("secret") is True,
        "follows_language": raw["type"] == "choice" and raw.get("follows_language") is True,
    }


def summary(plugin_id: str) -> tuple[str, bool, dict[str, Any]]:
    """Return name, whether there is a large view, and the default settings from plugin.json."""
    description = manifest(plugin_id)
    if description is None:
        return plugin_id, False, {}
    defaults = {
        setting["key"]: False if setting["type"] == "secret" else mock_values.default_of(setting)
        for setting in description.get("settings", [])
    }
    return description["name"]["de"], bool(description.get("detail")), defaults


def describe(plugin_id: str) -> Answer:
    """Answer GET /api/v2/plugins/<id>/describe from the plugin's plugin.json."""
    raw = manifest(plugin_id)
    if raw is None:
        return error(404, "unknown_plugin", "Dieses Widget gibt es nicht.")
    return 200, {
        "id": raw["id"],
        "name": _texts(raw["name"]),
        "summary": _texts(raw.get("summary")),
        "notice": _texts(raw.get("notice")),
        "icon": raw.get("icon"),
        "version": raw["version"],
        "interval_s": raw.get("interval_s"),
        "area": raw.get("area"),
        "regions": raw.get("regions", []),
        "network": raw.get("network", []),
        "uses": raw.get("uses", []),
        "detail": bool(raw.get("detail")),
        "settings": [
            _described_setting(setting, raw.get("reveals", []))
            for setting in raw.get("settings", [])
        ],
    }


def about(plugins: list[dict[str, Any]]) -> Answer:
    """Answer GET /api/v2/about as the service does: its texts, the sources of these plugins."""
    named = [
        (
            str(plugin["name"]),
            [
                {"licence": "", "url": "", **credit, "what": _texts(credit["what"])}
                for credit in (manifest(plugin["id"]) or {}).get("credits", [])
            ],
        )
        for plugin in plugins
    ]
    bundled = [
        {"licence": "", "url": "", **work, "what": _texts(work["what"])}
        for plugin in plugins
        for work in (manifest(plugin["id"]) or {}).get("licenses", [])
    ]
    return 200, about_page.build(about_page.read_texts(ABOUT_TEXTS, "de"), named, "de", bundled)


def _browses(plugin_id: str, key: str) -> bool:
    settings = (manifest(plugin_id) or {}).get("settings", [])
    return any(entry["key"] == key and entry.get("browse") is True for entry in settings)


def search(plugin_id: str, asked: dict[str, list[str]], scenario: dict[str, Any]) -> Answer:
    """Answer a search of a plugin: two invented hits, or what the special queries stand for.

    The first `busy_searches` of the scenario (counted down in it) find the service busy with
    two others, as the service answers a third search at a time. A setting with `browse` gets
    the suggestions of the test plugin `suggesting`, those whose name holds the query.
    """
    query, key = asked.get("q", [""])[0].strip(), asked.get("key", [""])[0]
    if scenario.get("busy_searches", 0) > 0:
        scenario["busy_searches"] -= 1
        return error(503, "busy", None)
    if _browses(plugin_id, key) and (query == "" or len(query) >= len("ab")):
        found = [hit for hit in SUGGESTIONS if query.lower() in hit["label"].lower()]
        return 200, {"results": found}
    if len(query) < len("ab") or query == QUERY_WITHOUT_HITS:
        return 200, {"results": []}
    if query == QUERY_SETUP:
        return error(422, "setup", SETUP_SENTENCE)
    if query == QUERY_SOURCE_DOWN:
        return error(502, "source_unavailable", SOURCE_DOWN_SENTENCE)
    stem = query[:4].upper()
    hits = [
        {"value": stem, "label": f"{query.capitalize()} Energie"},
        {"value": f"{stem}2", "label": f"{query.capitalize()} Logistik"},
    ]
    return 200, {"results": hits}


def places(query: str) -> Answer:
    """Answer GET /api/v2/places: the invented places whose name begins with the query."""
    if query == QUERY_SOURCE_DOWN:
        return error(502, "source_unavailable", SOURCE_DOWN_SENTENCE)
    found = [place for place in PLACES if str(place["name"]).lower().startswith(query.lower())]
    return 200, {"results": found if len(query) >= len("ab") else []}


def merge(target: dict[str, Any], changes: dict[str, Any]) -> None:
    """Put `changes` into `target`. Dictionaries are merged, everything else is replaced."""
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge(target[key], value)
        else:
            target[key] = value


def apply_settings(
    sections: dict[str, Any], body: dict[str, Any], plugins: list[dict[str, Any]], now: int
) -> Answer | None:
    """Put the settings of a POST /api/v2/settings into the state, in the form the service stores.

    Returns the error answer the service gives for a key or a value it refuses, else None.
    """
    refusal, core = mock_checks.core_settings(body, mock_checks.catalog(plugins))
    if refusal is not None:
        return refusal
    asked = {"place_names": sections["slideshow"]["place_names"], "language": sections["language"]}
    for key in asked.keys() & core.keys():  # a decision: nobody is asked any more
        asked[key]["ask"] = False
    core.pop("language_decided", None)  # kept by the service as `language.ask` above
    if core.pop("country_decided", False):
        sections["context"]["country_ask"] = False
    core = mock_fullscreen.chosen(sections["slideshow"], core, now)
    for key, value in core.items():
        *way, last = SETTINGS[key]
        target = sections
        for step in way:
            target = target[step]
        target[last] = value
    return None


def mark_failed(plugins: list[dict[str, Any]], failed: Any) -> bool:
    """Mark a display part the display reported as failed, as the service does. True if one was."""
    if not isinstance(failed, dict):
        return False
    for entry in plugins:
        if entry["id"] == failed.get("plugin"):
            entry.update(status="error", fault="display", display_failure=failed.get("reason"))
            return True
    return False


def change_plugin(
    plugins: list[dict[str, Any]], plugin_id: str, body: dict[str, Any]
) -> Answer | None:
    """Carry out a POST /api/v2/plugins/<id>. Of a secret only "set or not" is kept.

    A day or a list the real service would refuse is refused here as well: the answer says so
    and nothing changes. Otherwise None.
    """
    entry = next((plugin for plugin in plugins if plugin["id"] == plugin_id), None)
    if entry is None:
        return mock_checks.unknown_plugin()
    settings = (manifest(plugin_id) or {}).get("settings", [])
    refused = mock_values.unfit(settings, body.get("settings", {}))
    if refused is not None:
        return error(400, "invalid_setting", f"Diese Angabe passt nicht. ({refused})")
    if mock_values.unknown_handle(settings, body.get("settings", {}), entry["settings"]):
        return error(400, "address_not_allowed", "Diese Adresse darf Aludra nicht abrufen.")
    changes = mock_values.shown(settings, body.get("settings", {}))
    if mock_values.twice(settings, changes):
        return error(400, "address_duplicate", "Diese Adresse steht schon in der Liste.")
    if "enabled" in body:
        entry["enabled"] = body["enabled"]
    entry["settings"].update(changes)
    entry["allow"].update(body.get("allow", {}))
    if "position" in body:
        plugins.remove(entry)
        plugins.insert(max(0, min(len(plugins), int(body["position"]))), entry)
    return None


def press(device: dict[str, Any], long: bool) -> None:
    """Switch the screen as a press on the power button does.

    Short: a lit screen goes off, a dark one on. Held: on (the event `shutdown` follows).
    """
    lit = device.get("screen") == "on" and not device.get("night")
    off = lit and not long
    device["screen"], device["night"] = ("off", True) if off else ("on", False)


def _refusal(path: str, body: dict[str, Any], sections: dict[str, Any]) -> Answer | None:
    """Return the error answer the service gives for a POST of `act`, None if it is taken."""
    paired = [entry["id"] for entry in sections["pairing"]["devices"]]
    checks = {
        "/api/v2/pairing/forget": lambda: mock_checks.forget_device(body, paired),
        "/api/v2/device": lambda: mock_checks.device(body),
        "/api/v2/clock": lambda: mock_checks.clock(body),
    }
    return checks[path]() if path in checks else None


WIFI_ACTIONS = {"/api/v2/wifi": mock_wifi.connect, "/api/v2/wifi/forget": mock_wifi.forget}


def act(  # noqa: PLR0911 - one answer for each kind of address
    path: str, body: dict[str, Any], sections: dict[str, Any], scenario: dict[str, Any]
) -> Answer:
    """Carry out a POST that concerns the device: its actions, Wi-Fi, the clock and pairing."""
    device, pairing = sections["device"], sections["pairing"]
    refusal = _refusal(path, body, sections)
    if refusal is not None:
        return refusal
    if path.startswith("/api/v2/update"):
        return mock_update.act(path, body, device)
    if path.startswith("/api/v2/pairing/"):
        return mock_pairing.act(path, body, pairing, scenario)
    if checked := mock_entry_check.CHECK.match(path):
        language = sections["context"]["language"]
        found = [one for one in sections["plugins"] if one["id"] == checked.group(1)]
        stored = found[0]["settings"] if found else {}
        return mock_entry_check.check(manifest(checked.group(1)), body, stored, language)
    if path == "/api/v2/device":
        if device.get("screen") != "off":  # switched off with the button: only the button helps
            device["night"] = body.get("action") == "sleep"
        if body.get("action") == "diagnosis":
            device["diagnosis"] = scenario.get("diagnosis", "written")
    elif path in WIFI_ACTIONS:
        return WIFI_ACTIONS[path](device["wifi"], body)
    elif path != "/api/v2/clock":
        return NOT_FOUND
    return OK


def plugin_entry(plugin_id: str, changes: dict[str, Any], now: int) -> dict[str, Any]:
    """Return the state entry of one plugin: the example entry with a scenario's changes.

    `now` is the moment of the mock. Data that is there was fetched five minutes before.
    """
    name, has_detail, settings = summary(plugin_id)
    directory = plugin_directory(plugin_id)
    data = mock_views.read_data(directory)
    entry: dict[str, Any] = {
        "id": plugin_id, "name": name, "version": "1.0.0", "origin": "builtin", "enabled": True,
        "has_detail": has_detail, "path": str(directory), "status": "ok", "display_failure": None,
        "updated": now - 300 if data is not None else None, "message": None, "fault": None,
        "settings": {**settings, **mock_views.example_settings(directory)}, "data": data,
        **declared(plugin_id),
    }  # fmt: skip
    changes = dict(changes)
    data_file = changes.pop("data_file", None)
    if data_file is not None:
        entry["data"] = mock_views.read_data(directory, str(data_file))
    if "path" in changes:
        changes["path"] = str(REPO / str(changes["path"]))
    merge(entry, changes)
    return entry
