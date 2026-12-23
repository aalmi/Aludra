"""What the mock service lists of a plugin for the widget page, and the country of the frame.

Part of display/tests/mock_service.py (see there). The fields come from the code of the service
itself (service/frame_service/api_v2/plugin_listing.py) and the plugin's plugin.json, for the
country and the place of the mock's context. So the mock never tells a fit the service would
not. A scenario may still set any of them on a plugin (`"availability": "elsewhere"`).
"""

from __future__ import annotations

import functools
import time
from typing import Any

from display.tests import mock_checks, mock_fullscreen, mock_settings
from service.frame_service import countries
from service.frame_service.api_v2.plugin_listing import listing
from service.frame_service.plugins.availability import misfit
from service.frame_service.plugins.manifest import Manifest, ManifestError, load_manifest

NOT_FOUND = 404


@functools.cache
def manifest(plugin_id: str) -> Manifest | None:
    """Return the checked description of a plugin, None without one or with a faulty one.

    The service lists a plugin whose description it refuses as worldwide (`listing(None, ...)`),
    the test plugins without plugin.json stand for such.
    """
    try:
        return load_manifest(mock_settings.plugin_directory(plugin_id))
    except ManifestError:
        return None


def frame(context: dict[str, Any]) -> dict[str, Any]:
    """Return the language, the country and the place of the frame as the listing needs them."""
    return {
        "language": context.get("language", "de"),
        "country": context.get("country", "DE"),
        "place": context.get("place"),
    }


def listed(plugin: dict[str, Any], context: dict[str, Any], scenario: dict[str, Any]) -> None:
    """Fill in the listing fields of one plugin entry. What the scenario sets on it stays."""
    forced = scenario.get("plugins", {}).get(plugin["id"], {})
    fields = listing(manifest(plugin["id"]), frame(context))
    plugin.update({key: value for key, value in fields.items() if key not in forced})


def completed(state: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any]:
    """Fill in the full screen, the country and what each plugin entry lists, in place."""
    mock_fullscreen.completed(state["slideshow"], state["time"]["now"])
    context = state["context"]
    code, language = context.get("country", "DE"), context.get("language", "de")
    context["country_name"] = countries.name(code, language)
    context.setdefault("country_ask", False)
    context.setdefault("country_paused", [])
    for plugin in state["plugins"]:
        listed(plugin, context, scenario)
    return state


def refusal(
    plugins: list[dict[str, Any]], plugin_id: str, body: dict[str, Any], context: dict[str, Any]
) -> mock_settings.Answer | None:
    """Return the answer of the service to switching on a plugin that runs elsewhere, else None.

    An availability the scenario sets on the entry counts, as it does in the state.
    """
    entry = next((plugin for plugin in plugins if plugin["id"] == plugin_id), None)
    if entry is None or body.get("enabled") is not True:
        return None
    availability = (
        entry.get("availability") or listing(manifest(plugin_id), frame(context))["availability"]
    )
    if availability != "elsewhere":
        return None
    sentence = "Dieses Widget läuft hier nicht."
    return mock_checks.error(422, "not_available_here", sentence)


def country_lists(
    plugins: list[dict[str, Any]], context: dict[str, Any], scenario: dict[str, Any]
) -> mock_settings.Answer:
    """Answer `GET /api/v2/countries` with the lists of the service for the mock's plugins.

    The suggestion comes from the language only: the time zone of the Mac running the checks says
    nothing about the frame. A scenario sets any field of the answer itself (`countries`).
    """
    language = context.get("language", "de")
    found = [manifest(plugin["id"]) for plugin in plugins]
    answer = {
        "current": context.get("country", "DE"),
        "suggested": countries.suggested({}, language),
        "offered": countries.offered([entry for entry in found if entry], language),
        "all": countries.listed(countries.codes(), language),
    }
    answer.update(scenario.get("countries", {}))
    # Offered countries given as codes (views that must not change with the plugins) get names.
    if all(isinstance(code, str) for code in answer["offered"]):
        answer["offered"] = countries.listed(answer["offered"], language)
    return 200, answer


def country_effect(
    plugins: list[dict[str, Any]], code: str, context: dict[str, Any], scenario: dict[str, Any]
) -> mock_settings.Answer:
    """Answer `GET /api/v2/countries/<code>/effect` by the rule of the service (plugins.pausing).

    A scenario lets every such question fail with a status (`effect_fail`: 503 or 404) and lets
    the answer for a code come late (`effect_s`: code -> seconds).
    """
    time.sleep(float(scenario.get("effect_s", {}).get(code, 0)))
    failure = scenario.get("effect_fail")
    if failure is not None or code not in countries.codes():
        status = int(failure or NOT_FOUND)
        return mock_checks.error(
            status, "not_found" if status == NOT_FOUND else "busy", "Nicht da."
        )
    paused = [entry["id"] for entry in context.get("country_paused", [])]
    changing = code != context.get("country", "DE")

    def runs(plugin: dict[str, Any]) -> bool:
        found = manifest(plugin["id"])
        return found is None or misfit(found, code, context.get("place")) is None

    def named(found: list[dict[str, Any]]) -> list[dict[str, str]]:
        return [{"id": entry["id"], "name": entry["name"]} for entry in found] if changing else []

    stopping = [plugin for plugin in plugins if plugin.get("enabled") and not runs(plugin)]
    returning = [plugin for plugin in plugins if plugin["id"] in paused and runs(plugin)]
    answer = {"country": code, "would_pause": named(stopping), "would_return": named(returning)}
    return 200, answer
