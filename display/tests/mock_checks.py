"""What the mock service refuses: wherever the real service has a function that decides, that one.

Part of display/tests/mock_service.py (see there). A request the service would refuse with an
error is refused by the mock as well, with the same status, code and sentence. The display
treats an error answer differently from a success (a refused report, for one, is dropped). The
rules are not copied: the functions and sentences of the service are called and imported, so a
rule changed on one side cannot leave the tests of the display behind. Each function returns
the error answer, or None if the request is taken.
"""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import Any

from service.frame_service.api_v2 import routes, system_routes
from service.frame_service.api_v2.settings import InvalidSettingError, accepted
from service.frame_service.known_networks import CredentialsError, checked
from service.frame_service.plugins.manager import DISPLAY_FAILURES
from service.frame_service.system.clock import valid_local_time

REPO = Path(__file__).resolve().parents[2]
# Where the mock finds plugins (mock_settings.plugin_directory): all of them are installed.
PLUGIN_FOLDERS = (REPO / "plugins", REPO / "display/tests/plugins")
Answer = tuple[int, Any]
# The actions of POST /api/v2/device (routes.post_device keeps them in a local table).
DEVICE_ACTIONS = ("restart", "shutdown", "wake", "sleep", "diagnosis")


def catalog(plugins: list[dict[str, Any]]) -> set[str]:
    """Return the ids of the installed plugins, as the catalog of the service knows them.

    The service knows every installed plugin, whether the state of a scenario lists it or not.
    """
    installed = {path.name for folder in PLUGIN_FOLDERS for path in folder.iterdir()}
    return installed | {entry["id"] for entry in plugins}


def error(status: int, code: str, message: str | None) -> Answer:
    """Return an error answer in the shape of the contract."""
    return status, {"error": {"code": code, "message": message}}


def core_settings(body: dict[str, Any], plugin_ids: Collection[str]) -> tuple[Answer | None, Any]:
    """Check a POST /api/v2/settings as the service does. Return (refusal, settings to store)."""
    try:
        core = accepted(body, set(plugin_ids))
    except InvalidSettingError as refused:
        return error(400, "invalid_setting", f"{routes.INVALID} ({refused.key})"), {}
    core.pop("place_names_decided", None)  # kept by the service, not part of the state
    return None, core


def report(body: dict[str, Any], plugins: list[dict[str, Any]]) -> Answer | None:
    """Check a POST /api/v2/display as routes.post_display does (`plugins`: the state's list)."""
    plugin_ids = catalog(plugins)
    detail, photo, failed = body.get("detail"), body.get("photo"), body.get("failed")
    known = detail is None or (isinstance(detail, str) and detail in plugin_ids)
    usable_failure = "failed" not in body or (
        isinstance(failed, dict)
        and failed.get("plugin") in plugin_ids
        and failed.get("reason") in DISPLAY_FAILURES
    )
    if not known or not (photo is None or isinstance(photo, str)) or not usable_failure:
        return error(400, "bad_request", routes.INVALID)
    return None


def device(body: dict[str, Any]) -> Answer | None:
    """Check a POST /api/v2/device."""
    if body.get("action") not in DEVICE_ACTIONS:
        return error(400, "unknown_action", routes.UNKNOWN_ACTION)
    return None


def unknown_plugin() -> Answer:
    """Return what a POST /api/v2/plugins/<id> for a plugin that is not there gets."""
    return error(404, "unknown_plugin", routes.UNKNOWN_PLUGIN)


def _credentials(problem: CredentialsError) -> Answer:
    if problem.reason == "password":
        return error(400, "invalid_password", system_routes.BAD_PASSWORD)
    return error(400, "invalid_network", system_routes.NO_NETWORK)


def wifi(body: dict[str, Any], known: Collection[str]) -> Answer | None:
    """Check a POST /api/v2/wifi as system.wifi.Wifi.connect does (`known`: the stored names)."""
    ssid, password, hidden = body.get("ssid"), body.get("password"), body.get("hidden")
    try:
        if not isinstance(ssid, str):
            raise CredentialsError("network")
        if password is None:
            checked(ssid, "")
            if ssid not in known:
                return error(400, "unknown_network", system_routes.UNKNOWN_NETWORK)
        elif isinstance(password, str) and isinstance(hidden, (bool, type(None))):
            checked(ssid, password, hidden is True)
        else:
            raise CredentialsError("network")
    except CredentialsError as problem:
        return _credentials(problem)
    return None


def forget_wifi(body: dict[str, Any], known: Collection[str]) -> Answer | None:
    """Check a POST /api/v2/wifi/forget as system.wifi.Wifi.forget does."""
    ssid = body.get("ssid")
    if not isinstance(ssid, str):
        return _credentials(CredentialsError("network"))
    if ssid not in known:
        return error(400, "unknown_network", system_routes.UNKNOWN_NETWORK)
    return None


def clock(body: dict[str, Any]) -> Answer | None:
    """Check a POST /api/v2/clock."""
    local = body.get("local")
    if not isinstance(local, str) or not valid_local_time(local):
        return error(400, "invalid_time", system_routes.BAD_TIME)
    return None


def forget_device(body: dict[str, Any], paired: Collection[str]) -> Answer | None:
    """Check a POST /api/v2/pairing/forget (`paired`: the ids of the paired devices)."""
    if body.get("id") not in paired:
        return error(404, "unknown_device", None)
    return None
