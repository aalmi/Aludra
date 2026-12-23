"""The check of a new entry of a list with `check` (own feeds) in the mock service.

Part of display/tests/mock_service.py (see there). POST /api/v2/plugins/<id>/check: the address
is refused by the function of the service, with its codes (api_v2/entry_check.py). Nothing is
fetched: an address with NO_FEED in it is no feed, an address with SLOW in it takes SLOW_S. Any
other is a feed named FEED_NAME where the user typed no name.
"""

from __future__ import annotations

import json
import re
from typing import Any

from display.tests import mock_values
from display.tests.mock_checks import error
from service.frame_service.api_v2 import entry_check
from service.frame_service.plugins import addresses

CHECK = re.compile(r"^/api/v2/plugins/([a-z][a-z0-9_]+)/check$")
FEED_NAME = "Mein Feed"
NO_FEED = "kein-feed"
SLOW, SLOW_S = "langsam", 3.0
Answer = tuple[int, Any]


def delay_s(path: str, body: dict[str, Any], scenario: dict[str, Any]) -> float:
    """Return how long the answer to a POST takes. Meanwhile other requests are answered."""
    slow = CHECK.match(path) and SLOW in json.dumps(body)
    return SLOW_S if slow else float(scenario.get("answer_s", {}).get(path, 0))


def check(
    manifest: dict[str, Any] | None, body: dict[str, Any], stored: dict[str, Any], language: str
) -> Answer:
    """Answer the check of one entry as the service would, without fetching anything."""
    settings = (manifest or {}).get("settings", [])
    spec = next((raw for raw in settings if raw["key"] == body.get("key")), None)
    if spec is None or spec.get("check") is not True:
        return error(404, "unknown_plugin", entry_check.UNKNOWN_PLUGIN)
    entry = body.get("entry")
    if not isinstance(entry, dict) or set(entry) != {field["key"] for field in spec["fields"]}:
        return error(400, "invalid_setting", entry_check.INVALID)
    if mock_values.unknown_handle([spec], {spec["key"]: [entry]}, stored):
        return error(400, "address_not_allowed", entry_check.ADDRESS_CODES["not_allowed"][1])
    field = next(field for field in spec["fields"] if field["type"] == "url")
    url, kept = field["key"], field.get("secret") and mock_values.is_handle(entry[field["key"]])
    try:
        address = entry[url] if kept else addresses.checked(entry[url])
    except addresses.AddressError as refused:
        unfit = ("invalid_setting", entry_check.INVALID)
        code, message = entry_check.ADDRESS_CODES.get(refused.reason, unfit)
        return error(400, code, message)
    if NO_FEED in address:
        sentence = (manifest or {}).get("messages", {}).get("own_no_feed", {})
        return error(422, "entry_refused", sentence.get(language) or sentence.get("en"))
    return 200, {"entry": {**entry, url: address, "name": entry.get("name") or FEED_NAME}}
