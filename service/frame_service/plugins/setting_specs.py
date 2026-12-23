"""Checking the settings a plugin declares in its description (`plugin.json`).

Every setting becomes a `SettingSpec`, from which both surfaces build the page of the plugin.
`settings` raises `SettingError` naming the first fault. The module `manifest` checks the rest
of the description. The contract is docs/plugins.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import patterns

MAX_SETTINGS = 40
KEY = re.compile(r"[a-z][a-z0-9_]{0,30}")
TYPES = ("text", "number", "switch", "choice", "place", "search", "secret", "date", "list")
# What an entry of a list holds. `url` only there: an address the user gives the plugin to fetch.
FIELD_TYPES = ("text", "number", "switch", "choice", "date", "url")
MAX_FIELDS = 8
ITEM_MAX = 100
ITEM_FIELD = re.compile(r"\{([^{}]*)\}")
PATTERN_TYPES = ("text", "secret", "search")


class SettingError(ValueError):
    """A setting of a plugin is not valid. The message says why."""


@dataclass(frozen=True)
class SettingSpec:
    """One setting of a plugin as its description declares it."""

    key: str
    type: str
    label: dict[str, str]
    default: Any = None
    options: tuple[dict[str, Any], ...] = ()  # choice: {"value": str, "label": {...}}
    minimum: float | None = None
    maximum: float | None = None
    pattern: str | None = None
    max_items: int | None = None  # search, list: the value is a list of at most this many
    display_only: bool = False
    hint: dict[str, str] = field(default_factory=dict)  # a sentence below the setting
    year: bool = True  # date: False for a day without a year
    fields: tuple[SettingSpec, ...] = ()  # list: what every entry holds
    item: str | None = None  # list: pattern of the row of an entry, "{key}" stands for a field
    browse: bool = False  # search: suggestions before anything is typed
    # search: the value is shown below the label of a chosen hit. Most values are ids that say
    # nothing to the user (a slug, a number), a ticker symbol does.
    show_value: bool = False
    # url (a field): the data part may reach the host of the address, on port 443 (addresses.py)
    network: bool = False
    # url (a field): the address is a secret, no surface ever gets it back (hidden.py)
    secret: bool = False
    # list: the data part checks a new or changed entry before it is stored (`check()`)
    check: bool = False
    # choice (a field): a new entry starts with the language of the frame where it is an option
    follows_language: bool = False


def _require(condition: object, message: str) -> None:
    if not condition:
        raise SettingError(message)


def texts(value: Any, what: str) -> dict[str, str]:
    """Return a mapping language -> text. A plain string counts for every language."""
    if isinstance(value, str):
        return {"de": value}
    valid = isinstance(value, dict) and all(
        isinstance(language, str) and isinstance(text, str) for language, text in value.items()
    )
    _require(valid and value, f"{what} must be a text or an object of texts per language")
    return dict(value)


def _optional_texts(value: Any, what: str) -> dict[str, str]:
    return {} if value is None else texts(value, what)


def _options(raw: Any, where: str) -> tuple[dict[str, Any], ...]:
    _require(isinstance(raw, list) and raw, f"{where}: a choice needs options")
    options = []
    for entry in raw:
        option = entry if isinstance(entry, dict) else {"value": entry}
        value = option.get("value")
        _require(isinstance(value, str) and value, f"{where}: an option needs a text value")
        label = texts(option.get("label", value), f"{where}: label of option {value}")
        options.append({"value": value, "label": label})
    values = [option["value"] for option in options]
    _require(len(set(values)) == len(values), f"{where}: an option occurs twice")
    return tuple(options)


def _number(raw: dict[str, Any], name: str, where: str) -> float | None:
    value = raw.get(name)
    valid = value is None or (isinstance(value, (int, float)) and not isinstance(value, bool))
    _require(valid, f"{where}: {name} must be a number")
    return value


def _pattern(raw: dict[str, Any], kind: str, where: str) -> str | None:
    pattern = raw.get("pattern")
    if pattern is None:
        return None
    _require(kind in PATTERN_TYPES, f"{where}: pattern is not allowed for {kind}")
    _require(isinstance(pattern, str), f"{where}: pattern must be text")
    try:
        patterns.check(pattern)
    except patterns.PatternError as error:
        message = f"{where}: pattern is not a regular expression a plugin may use: {error}"
        raise SettingError(message) from error
    return str(pattern)


def _max_items(raw: dict[str, Any], kind: str, where: str) -> int | None:
    max_items = raw.get("max")
    _require(kind != "list" or max_items is not None, f"{where}: a list needs max")
    if kind not in ("search", "list") or max_items is None:
        return None
    whole = isinstance(max_items, int) and not isinstance(max_items, bool)
    countable = whole and 1 <= max_items <= MAX_SETTINGS
    _require(countable, f"{where}: max must be a small whole number")
    return int(max_items)


def _fields(raw: Any, key: str, where: str) -> tuple[SettingSpec, ...]:
    countable = isinstance(raw, list) and 1 <= len(raw) <= MAX_FIELDS
    _require(countable, f"{where}: a list needs 1 to {MAX_FIELDS} fields")
    fields = tuple(_setting(entry, owner=key) for entry in raw)
    keys = [spec.key for spec in fields]
    _require(len(set(keys)) == len(keys), f"{where}: a field key occurs twice")
    return fields


def _item(raw: Any, fields: tuple[SettingSpec, ...], where: str) -> str:
    if raw is None:
        raw = "{" + fields[0].key + "}"  # without a pattern the first field is the row
    plain = isinstance(raw, str) and 0 < len(raw) <= ITEM_MAX and raw.isprintable()
    _require(plain, f"{where}: item must be a text of at most {ITEM_MAX} characters")
    known = {spec.key for spec in fields}
    hidden = {spec.key for spec in fields if spec.secret}
    for name in ITEM_FIELD.findall(raw):
        _require(name in known, f"{where}: item names the unknown field {name!r}")
        _require(name not in hidden, f"{where}: item names the secret field {name!r}")
    return str(raw)


def _browse(raw: dict[str, Any], kind: str, where: str) -> bool:
    browse = raw.get("browse", False)
    _require(isinstance(browse, bool), f"{where}: browse must be true or false")
    _require(kind == "search" or not browse, f"{where}: browse is only for a search")
    return bool(browse)


def _show_value(raw: dict[str, Any], kind: str, where: str) -> bool:
    shown = raw.get("show_value", False)
    _require(isinstance(shown, bool), f"{where}: show_value must be true or false")
    _require(kind == "search" or not shown, f"{where}: show_value is only for a search")
    return bool(shown)


def _flag(raw: dict[str, Any], name: str, allowed: bool, where: str, only: str) -> bool:
    """Return an optional true or false of a setting that only one type may carry."""
    value = raw.get(name, False)
    _require(isinstance(value, bool), f"{where}: {name} must be true or false")
    _require(allowed or not value, f"{where}: {name} is only for {only}")
    return bool(value)


def _no_preset_hosts(
    raw: dict[str, Any], kind: Any, fields: tuple[SettingSpec, ...], where: str
) -> None:
    """Refuse an address preset by the plugin where addresses open hosts (`network`).

    Those hosts are the user's choice: a default would open hosts that neither `network` names
    nor the user typed. Neither a list of such entries nor such a field has one.
    """
    default = raw.get("default")
    here = kind == "url" and raw.get("network") is True
    _require(
        not (here and default is not None), f"{where}: an address that opens a host has no default"
    )
    opens = any(field.type == "url" and field.network for field in fields)
    _require(not (opens and default), f"{where}: a list whose addresses open hosts has no default")


def _setting(raw: Any, owner: str | None = None) -> SettingSpec:
    """Check one setting, or one field of the list setting `owner` (fewer types allowed)."""
    prefix, noun = (f"setting {owner}: ", "field") if owner else ("", "setting")
    _require(isinstance(raw, dict), f"{prefix}a {noun} must be an object")
    key, kind = raw.get("key"), raw.get("type")
    _require(
        isinstance(key, str) and KEY.fullmatch(key), f"{prefix}{noun} key {key!r} is not valid"
    )
    where = f"{prefix}{noun} {key}"
    _require(kind in (FIELD_TYPES if owner else TYPES), f"{where}: unknown type {kind!r}")
    _require(not (owner and "display_only" in raw), f"{where}: display_only is not allowed")
    year = raw.get("year", True)
    _require(kind != "date" or isinstance(year, bool), f"{where}: year must be true or false")
    fields = _fields(raw.get("fields"), key, where) if kind == "list" else ()
    _no_preset_hosts(raw, kind, fields, where)
    return SettingSpec(
        key=key,
        type=kind,
        label=texts(raw.get("label", key), f"{where}: label"),
        default=raw.get("default"),
        options=_options(raw.get("options"), where) if kind == "choice" else (),
        minimum=_number(raw, "min", where) if kind == "number" else None,
        maximum=_number(raw, "max", where) if kind == "number" else None,
        pattern=_pattern(raw, kind, where),
        max_items=_max_items(raw, kind, where),
        display_only=raw.get("display_only") is True,
        hint=_optional_texts(raw.get("hint"), f"{where}: hint"),
        year=year if kind == "date" else True,
        fields=fields,
        item=_item(raw.get("item"), fields, where) if kind == "list" else None,
        browse=_browse(raw, kind, where),
        show_value=_show_value(raw, kind, where),
        network=_flag(raw, "network", kind == "url", where, "a url field"),
        secret=_flag(raw, "secret", kind == "url", where, "a url field"),
        check=_flag(raw, "check", kind == "list", where, "a list"),
        follows_language=_flag(
            raw, "follows_language", kind == "choice" and owner is not None, where, "a choice field"
        ),
    )


def settings(raw: Any) -> tuple[SettingSpec, ...]:
    """Return the checked settings of a description, each key once."""
    _require(isinstance(raw, list) and len(raw) <= MAX_SETTINGS, "settings must be a list")
    specs = tuple(_setting(entry) for entry in raw)
    keys = [spec.key for spec in specs]
    _require(len(set(keys)) == len(keys), "a setting key occurs twice")
    return specs
