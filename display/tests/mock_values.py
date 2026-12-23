"""What the mock service knows about the values of plugin settings: defaults and a check.

Part of display/tests/mock_service.py (see there). The real rules are in
service/frame_service/plugins/values.py. Here stands what the tests of the display need of
them: the default of every type, and for the types `date` and `list` whether a value a page
sends would be taken, so that a refusal can be shown without a scenario that forces it. An
address (`url`) is checked by the function of the service itself.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from service.frame_service.plugins import addresses, hidden

DAY = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
DAY_OF_YEAR = re.compile(r"()([0-9]{2})-([0-9]{2})")
FIRST_YEAR, LAST_YEAR, LEAP_YEAR = 1900, 2199, 2000
TEXT_MAX = 200


def _first_option(raw: dict[str, Any]) -> Any:
    first = (raw.get("options") or [""])[0]
    return first["value"] if isinstance(first, dict) else first


def default_of(raw: dict[str, Any]) -> Any:
    """Return the value a setting has before the user chooses one (None for a secret)."""
    if raw.get("default") is not None:
        return raw["default"]
    fallbacks = {
        "text": "",
        "number": raw.get("min", 0),
        "switch": False,
        "choice": _first_option(raw),
        "search": [] if raw.get("max") else None,
        "date": "",
        "list": [],
        "url": "",
    }
    return fallbacks.get(raw["type"])


def _is_day(raw: dict[str, Any], value: str) -> bool:
    with_year = raw.get("year", True)
    found = (DAY if with_year else DAY_OF_YEAR).fullmatch(value)
    if found is None:
        return False
    year = int(found[1]) if with_year else LEAP_YEAR
    try:
        datetime.date(year, int(found[2]), int(found[3]))
    except ValueError:
        return False  # no such day
    return FIRST_YEAR <= year <= LAST_YEAR


def _is_text(raw: dict[str, Any], value: Any) -> bool:
    if not isinstance(value, str) or len(value) > TEXT_MAX:
        return False
    pattern = raw.get("pattern")
    return pattern is None or re.fullmatch(pattern, value.strip()) is not None


def _is_number(raw: dict[str, Any], value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return bool(raw.get("min", value) <= value <= raw.get("max", value))


def _is_entry(raw: dict[str, Any], value: Any) -> bool:
    fields = raw["fields"]
    if not isinstance(value, dict) or set(value) != {field["key"] for field in fields}:
        return False
    return all(fits(field, value[field["key"]]) for field in fields)


def _is_date(raw: dict[str, Any], value: Any) -> bool:
    return value == "" or (isinstance(value, str) and _is_day(raw, value))


def _is_list(raw: dict[str, Any], value: Any) -> bool:
    short = isinstance(value, list) and len(value) <= raw["max"]
    return short and all(_is_entry(raw, entry) for entry in value)


def _is_choice(raw: dict[str, Any], value: Any) -> bool:
    return value in [_first_option({"options": [option]}) for option in raw["options"]]


def _is_switch(_raw: dict[str, Any], value: Any) -> bool:
    return isinstance(value, bool)


def _is_url(raw: dict[str, Any], value: Any) -> bool:
    if raw.get("secret") and is_handle(value):
        return True
    try:
        addresses.checked(value)
    except addresses.AddressError:
        return False
    return True


CHECKS = {
    "date": _is_date,
    "list": _is_list,
    "text": _is_text,
    "number": _is_number,
    "switch": _is_switch,
    "choice": _is_choice,
    "url": _is_url,
}


def fits(raw: dict[str, Any], value: Any) -> bool:
    """Say whether the real service would take this value for a field of a list or a date."""
    check = CHECKS.get(raw["type"])
    return check is None or check(raw, value)  # the other types are taken as they come


def is_handle(value: Any) -> bool:
    """Say whether a value stands for a stored secret address (service: plugins/hidden.py)."""
    return isinstance(value, str) and value.startswith(hidden.HANDLE)


def unknown_handle(
    settings: list[dict[str, Any]], changes: dict[str, Any], stored: dict[str, Any]
) -> bool:
    """Say whether a change names a secret address by a handle that is not in the stored list."""
    for raw in settings:
        secret = [field["key"] for field in raw.get("fields", []) if field.get("secret")]
        if not secret:
            continue
        known = [entry[key] for entry in stored.get(raw["key"], []) for key in secret]
        given = [entry[key] for entry in changes.get(raw["key"], []) for key in secret]
        if any(is_handle(value) and value not in known for value in given):
            return True
    return False


def _shown(raw: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    secret = [field["key"] for field in raw.get("fields", []) if field.get("secret")]
    return {
        key: hidden.handle(value) if key in secret and not is_handle(value) else value
        for key, value in entry.items()
    }


def shown(settings: list[dict[str, Any]], changes: dict[str, Any]) -> dict[str, Any]:
    """Return changed settings as the state shows them: of a secret only that it is there."""
    described = {raw["key"]: raw for raw in settings}
    result: dict[str, Any] = {}
    for key, value in changes.items():
        raw = described.get(key, {"type": ""})
        if raw["type"] == "secret":
            result[key] = bool(value)
        elif raw["type"] == "list":
            result[key] = [_shown(raw, entry) for entry in value]
        else:
            result[key] = value
    return result


def twice(settings: list[dict[str, Any]], changes: dict[str, Any]) -> bool:
    """Say whether a changed list holds the same address twice, which the service refuses."""
    for raw in settings:
        value = changes.get(raw["key"]) if raw["type"] == "list" else None
        entries: list[Any] = value if isinstance(value, list) else []
        for field in raw.get("fields", []) if entries else []:
            given = [entry[field["key"]] for entry in entries if entry[field["key"]]]
            if field["type"] == "url" and field.get("network") and len(given) != len(set(given)):
                return True
    return False


def unfit(settings: list[dict[str, Any]], changes: dict[str, Any]) -> str | None:
    """Return the key of the first changed `date` or `list` whose value would be refused."""
    described = {raw["key"]: raw for raw in settings if raw["type"] in ("date", "list")}
    for key, value in changes.items():
        if key in described and not fits(described[key], value):
            return key
    return None
