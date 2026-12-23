"""The values of plugin settings: defaults, checking what a surface sends, hiding secrets.

Every value is checked against the description of its setting (type, range, length),
whatever the surface has checked before.
"""

from __future__ import annotations

import datetime
import math
import re
from typing import Any

from ..settings import CONTROL_CHARACTERS
from . import addresses, hidden
from .manifest import Manifest
from .patterns import TEXT_MAX
from .setting_specs import SettingSpec

LATITUDE_MAX, LONGITUDE_MAX = 90, 180
DAY = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
DAY_OF_YEAR = re.compile(r"()([0-9]{2})-([0-9]{2})")
FIRST_YEAR, LAST_YEAR = 1900, 2199
LEAP_YEAR = 2000  # a day without a year may be 29 February


class InvalidValueError(ValueError):
    """A value does not fit its setting. `key` names the setting.

    `reason` says more where the surfaces have a sentence for it: why an address is refused
    (`addresses.NOT_HTTPS`, `addresses.NOT_ALLOWED`, `addresses.DUPLICATE`), else None.
    """

    def __init__(self, key: str, reason: str | None = None) -> None:
        """Remember the key of the setting and, where known, why."""
        super().__init__(key)
        self.key = key
        self.reason = reason


def default_value(spec: SettingSpec) -> Any:
    """Return the value a setting has before the user chooses one."""
    fallbacks: dict[str, Any] = {
        "text": "",
        "secret": "",
        "number": spec.minimum if spec.minimum is not None else 0,
        "switch": False,
        "choice": spec.options[0]["value"] if spec.options else "",
        "place": None,
        "search": [] if spec.max_items else None,
        "date": "",
        "list": [],
        "url": "",
    }
    try:
        return checked(spec, spec.default) if spec.default is not None else fallbacks[spec.type]
    except InvalidValueError:
        return fallbacks[spec.type]  # a default that breaks the plugin's own rules


def _text(spec: SettingSpec, value: Any) -> str:
    valid = isinstance(value, str) and len(value) <= TEXT_MAX
    if not valid or CONTROL_CHARACTERS.search(value):
        raise InvalidValueError(spec.key)
    text = str(value).strip()
    if spec.pattern and not re.fullmatch(spec.pattern, text):
        raise InvalidValueError(spec.key)
    return text


def _number(spec: SettingSpec, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidValueError(spec.key)
    if isinstance(value, float) and not math.isfinite(value):
        raise InvalidValueError(spec.key)  # NaN and infinity are no JSON
    below = spec.minimum is not None and value < spec.minimum
    above = spec.maximum is not None and value > spec.maximum
    if below or above:
        raise InvalidValueError(spec.key)
    return value


def _place(spec: SettingSpec, value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    try:
        name = _text(spec, value["name"])
        latitude, longitude = float(value["lat"]), float(value["lon"])
    except (KeyError, TypeError, ValueError, OverflowError) as error:  # Overflow: 400 digits
        raise InvalidValueError(spec.key) from error
    if not (abs(latitude) <= LATITUDE_MAX and abs(longitude) <= LONGITUDE_MAX):
        raise InvalidValueError(spec.key)
    return {"name": name, "lat": latitude, "lon": longitude}


def _hit(spec: SettingSpec, value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise InvalidValueError(spec.key)
    found = _text(spec, value.get("value"))
    label = value.get("label", "")
    plain = isinstance(label, str) and len(label) <= TEXT_MAX
    if not found or not plain or CONTROL_CHARACTERS.search(label):
        raise InvalidValueError(spec.key)
    return {"value": found, "label": " ".join(label.split())}


def _search(spec: SettingSpec, value: Any) -> Any:
    if not spec.max_items:
        return None if value is None else _hit(spec, value)
    if not isinstance(value, list) or len(value) > spec.max_items:
        raise InvalidValueError(spec.key)
    hits = [_hit(spec, entry) for entry in value]
    unique = {hit["value"]: hit for hit in hits}
    return list(unique.values())


def _url(spec: SettingSpec, value: Any) -> str:
    try:
        return addresses.checked(value)
    except addresses.AddressError as error:
        known = error.reason in (addresses.NOT_HTTPS, addresses.NOT_ALLOWED)
        raise InvalidValueError(spec.key, error.reason if known else None) from error


def _date(spec: SettingSpec, value: Any) -> str:
    if value == "":
        return ""  # not set
    form = DAY if spec.year else DAY_OF_YEAR
    match = form.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise InvalidValueError(spec.key)
    year = int(match[1]) if spec.year else LEAP_YEAR
    try:
        datetime.date(year, int(match[2]), int(match[3]))
    except ValueError as error:
        raise InvalidValueError(spec.key) from error  # no such day
    if not FIRST_YEAR <= year <= LAST_YEAR:
        raise InvalidValueError(spec.key)
    return str(value)


def checked_entry(spec: SettingSpec, value: Any) -> dict[str, Any]:
    """Return one entry of a list setting in its stored form. Raises InvalidValueError."""
    return _entry(spec, value)


def _entry(spec: SettingSpec, value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {field.key for field in spec.fields}:
        raise InvalidValueError(spec.key)
    try:
        return {field.key: checked(field, value[field.key]) for field in spec.fields}
    except InvalidValueError as error:
        # the list is the setting that is refused
        raise InvalidValueError(spec.key, error.reason) from error


def _list(spec: SettingSpec, value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > (spec.max_items or 0):
        raise InvalidValueError(spec.key)
    entries = [_entry(spec, entry) for entry in value]
    for field in spec.fields:
        given = [entry[field.key] for entry in entries if entry[field.key]]
        if field.type == "url" and field.network and len(given) != len(set(given)):
            raise InvalidValueError(spec.key, addresses.DUPLICATE)
    return entries


def checked(spec: SettingSpec, value: Any) -> Any:
    """Return the value in its stored form. Raises InvalidValueError if it does not fit."""
    if spec.type in ("text", "secret"):
        return _text(spec, value)
    if spec.type == "number":
        return _number(spec, value)
    if spec.type == "switch":
        if not isinstance(value, bool):
            raise InvalidValueError(spec.key)
        return value
    if spec.type == "choice":
        if value not in [option["value"] for option in spec.options]:
            raise InvalidValueError(spec.key)
        return value
    simple = {"place": _place, "date": _date, "list": _list, "search": _search, "url": _url}
    return simple[spec.type](spec, value)


def _stored_or_default(spec: SettingSpec, stored: dict[str, Any]) -> Any:
    try:
        return checked(spec, stored[spec.key])
    except (KeyError, InvalidValueError):
        return default_value(spec)  # never set, or set under an older description


def complete(manifest: Manifest, stored: dict[str, Any]) -> dict[str, Any]:
    """Return a value for every setting: the stored one if it still fits, else the default."""
    return {spec.key: _stored_or_default(spec, stored) for spec in manifest.settings}


def public(manifest: Manifest, values: dict[str, Any]) -> dict[str, Any]:
    """Return the values as a surface may see them: a secret says whether it is set (hidden.py)."""
    specs = {spec.key: spec for spec in manifest.settings}
    return {
        key: hidden.masked(specs[key], value) if key in specs else value
        for key, value in values.items()
    }


def own_hosts(manifest: Manifest, settings: dict[str, Any]) -> tuple[str, ...]:
    """Return the hosts the user named for the data part: of `url` fields with `network`.

    Only addresses that pass the check of the core count, whatever is stored.
    """
    found: list[str] = []
    for spec in manifest.settings:
        entries = settings.get(spec.key) if spec.type == "list" else None
        for entry in entries if isinstance(entries, list) else []:
            found += entry_hosts(spec, entry)
    return tuple(dict.fromkeys(found))


def entry_hosts(spec: SettingSpec, entry: Any) -> tuple[str, ...]:
    """Return the hosts of the `url` fields with `network` of one entry of a list setting."""
    keys = [field.key for field in spec.fields if field.type == "url" and field.network]
    return addresses.hosts_of([entry.get(key) for key in keys] if isinstance(entry, dict) else [])
