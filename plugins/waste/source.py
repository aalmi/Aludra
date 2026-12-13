"""Data part of the plugin `waste`: collection dates of a street from the regioIT Abfall-Navi."""

from __future__ import annotations

import datetime
import os
import re
import time
from pathlib import Path
from typing import Any

from frame_kit import net

from . import dates, directory

BASE_URL = "https://{provider}-abfallapp.regioit.de/abfall-app-{provider}/rest"
PROVIDER = re.compile(r"[a-z0-9-]{1,24}")
ENTRY_ID = re.compile(r"[0-9]{1,12}")
DATES_LIMIT_BYTES = 2_000_000
# A run asks for up to three lists one after the other (the streets of the town, kept for a day,
# then the kinds and the dates), and the service ends it after 30 s: with the 15 s of the kit
# each, a slow first answer would cost the whole run.
TIMEOUT_S = 8
MAX_LABEL_LENGTH = 200
# What is missing, as keys of `messages` in plugin.json: the service shows the sentence to it in
# the language of the frame.
SETUP_PROVIDER = "provider"
SETUP_TOWN = "town"
SETUP_STREET = "street"


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the collection days of the chosen street from today on."""
    settings = request["settings"]
    base_url = _base_url(settings)
    if base_url is None:
        return {"setup": SETUP_PROVIDER}
    town_id = _town_id(settings)
    if town_id is None:
        return {"setup": SETUP_TOWN}
    street = _chosen(settings.get("street"))
    if street is None or not _in_town(street, base_url, town_id, Path(request["files_dir"])):
        return {"setup": SETUP_STREET}
    now = time.time()
    kinds = dates.read_kinds(net.get_json(f"{base_url}/fraktionen", timeout_s=TIMEOUT_S))
    address = f"{base_url}/strassen/{street['value']}/termine"
    answer = net.get_json(address, limit_bytes=DATES_LIMIT_BYTES, timeout_s=TIMEOUT_S)
    collections = dates.read_collections(answer, kinds, datetime.date.fromtimestamp(now))
    return {"data": {"street": street, "collections": collections, "fetched": int(now)}}


def search(request: dict[str, Any]) -> dict[str, Any]:
    """Return the towns of the calendar or the streets of the chosen town that match a query.

    Raises:
        ValueError: The request names a setting that has no search, or no query text.
    """
    key, query = request["key"], request["query"]
    if key not in ("town", "street") or not isinstance(query, str):
        raise ValueError(f"no search for setting {key!r} with query {query!r}")
    settings = request["settings"]
    base_url = _base_url(settings)
    if base_url is None:
        return {"setup": SETUP_PROVIDER}
    files_dir = Path(request["files_dir"])
    if key == "town":
        return {"results": directory.matching(directory.towns(base_url, files_dir), query)}
    town_id = _town_id(settings)
    if town_id is None:
        return {"setup": SETUP_TOWN}
    return {"results": directory.matching(directory.streets(base_url, town_id, files_dir), query)}


def _in_town(street: dict[str, str], base_url: str, town_id: str, files_dir: Path) -> bool:
    """Tell whether the street belongs to the town: after a change of town it is chosen anew.

    Raises:
        ValueError: The town has no streets at all, which is a fault of the source.
    """
    streets = directory.streets(base_url, town_id, files_dir, timeout_s=TIMEOUT_S)
    if not streets:
        raise ValueError(f"no streets for town {town_id}")
    return any(entry["value"] == street["value"] for entry in streets)


def _base_url(settings: dict[str, Any]) -> str | None:
    """Return the address of the calendar, None when no calendar is chosen.

    Tests point the plugin at their own source with the variable the first service had.
    """
    override = os.environ.get("ALUDRA_WASTE")
    if override:
        return override.rstrip("/")
    provider = settings.get("provider")
    if not isinstance(provider, str) or not PROVIDER.fullmatch(provider):
        return None
    return BASE_URL.format(provider=provider)


def _town_id(settings: dict[str, Any]) -> str | None:
    """Return the id of the chosen town (tests may set it from outside), None without one."""
    override = os.environ.get("ALUDRA_WASTE_TOWN")
    if override:
        return override if ENTRY_ID.fullmatch(override) else None
    town = _chosen(settings.get("town"))
    return None if town is None else town["value"]


def _chosen(setting: Any) -> dict[str, str] | None:
    """Return a `search` setting as `{"value", "label"}`, None when nothing usable is chosen.

    The id becomes part of an address, so it is checked here as well as in the service.
    """
    if not isinstance(setting, dict):
        return None
    value, label = setting.get("value"), setting.get("label")
    if not isinstance(value, str) or not ENTRY_ID.fullmatch(value):
        return None
    return {"value": value, "label": label[:MAX_LABEL_LENGTH] if isinstance(label, str) else ""}
