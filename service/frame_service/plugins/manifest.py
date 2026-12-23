"""Reading and checking the description of a plugin (`plugin.json`).

A plugin whose description does not hold up is not loaded. The reason is shown in the
settings. Nothing from the description is used unchecked.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .. import PLUGIN_API_VERSION, languages
from . import declarations, listing, setting_specs
from .declarations import DeclarationError
from .listing import ListingError
from .setting_specs import SettingError, SettingSpec

FILE_NAME = "plugin.json"
SOURCE_NAME = "source.py"
MAX_BYTES = 64_000
MIN_INTERVAL_S = 60
MAX_INTERVAL_S = 366 * 86400  # a year: a number without end would be no pause the worker can keep
MAX_GAP_S = 24 * 3600
ID = re.compile(r"[a-z][a-z0-9_]{1,30}")
# A name, all names below one (`*.example.org`), or all names whose first part ends like the
# one given (`*-api.example.org`: `north-api.example.org`, not `north.api.example.org`).
HOST = re.compile(r"(\*[.-])?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
VERSION = re.compile(r"[0-9]+(\.[0-9]+){0,3}")
REGION = re.compile(r"[A-Z]{2}")
MESSAGE_KEY = re.compile(r"[a-z][a-z0-9_]{0,30}")
# A line drawing as the path of an SVG: commands, numbers and separators only.
ICON_PATH = re.compile(r"[MmLlHhVvCcSsQqTtAaZz0-9 .,-]{1,800}")
ICON_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
MAX_CREDITS = 20
CREDIT_TEXT_MAX = 80
# Where a source can be read about: encrypted, no query.
CREDIT_URL = re.compile(r"https://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(/[A-Za-z0-9._~/-]*)?")


class ManifestError(ValueError):
    """The description of a plugin is missing or not valid. The message says why."""


@dataclass(frozen=True)
class Manifest:
    """A checked description."""

    id: str
    name: dict[str, str]
    version: str
    interval_s: int | None  # None: no data part, or one that only runs when its inputs change
    min_gap_s: int  # least seconds between two starts of `fetch`, 0: no limit
    regions: tuple[str, ...]
    network: tuple[str, ...]
    uses: tuple[str, ...]
    detail: bool
    settings: tuple[SettingSpec, ...] = field(default_factory=tuple)
    shipped: bool = True  # False: a template for authors, left out of the image of the device
    summary: dict[str, str] = field(default_factory=dict)  # a sentence about the plugin
    # A condition of its use the surfaces show with its switch (unclear terms of a source).
    notice: dict[str, str] = field(default_factory=dict)
    icon: dict[str, str] | None = None  # {"path": line drawing on 24 x 24, "color": "#rrggbb"}
    has_source: bool = False  # the plugin has a data part (`source.py`)
    network_optional: bool = False  # the data part is also called without a way into the network
    live_interval_s: int | None = None  # seconds between fetches while the large view is open
    reveals: tuple[str, ...] = ()  # keys of the secrets the data make visible
    area: tuple[float, float, float, float] | None = None  # south, west, north, east
    # Origin and licence of pictures and data it brings along: a credit each, with `file`.
    licenses: tuple[dict[str, Any], ...] = ()
    # Where the data come from: {"what": {language: text}, "source", "licence", "url"} each.
    credits: tuple[dict[str, Any], ...] = ()
    # Sentences the data part names by key when a setting is missing: {key: {language: text}}.
    messages: dict[str, dict[str, str]] = field(default_factory=dict)
    category: str = listing.DEFAULT_CATEGORY  # the group of the list (module `listing`)
    content_languages: tuple[str, ...] = ()  # empty: the content follows the frame
    coverage: dict[str, str] = field(default_factory=dict)  # a short restriction per language
    source_countries: tuple[str, ...] = ()  # countries with sources of their own

    def sentence(self, text: str, language: str) -> str:
        """Return what the data part said in the language of the frame.

        A key of `messages` (`{"setup": "place"}`) gives its sentence in that language. Any
        other text (a plugin written before there were keys) is shown as it is.
        """
        found = self.messages.get(text)
        return languages.localized(found, language) if found else text


def _require(condition: object, message: str) -> None:
    if not condition:
        raise ManifestError(message)


def _texts(value: Any, what: str) -> dict[str, str]:
    """Return a mapping language -> text. A plain string counts for every language."""
    try:
        return setting_specs.texts(value, what)
    except SettingError as error:
        raise ManifestError(str(error)) from error


def _optional_texts(value: Any, what: str) -> dict[str, str]:
    return {} if value is None else _texts(value, what)


def _messages(value: Any) -> dict[str, dict[str, str]]:
    """Return the sentences a data part may name: key -> texts per language."""
    _require(isinstance(value, dict), "messages must be an object")
    for key in value:
        _require(isinstance(key, str) and MESSAGE_KEY.fullmatch(key), "messages: key is not valid")
    return {key: _texts(texts, f"messages: {key}") for key, texts in value.items()}


def _icon(value: Any) -> dict[str, str] | None:
    if value is None:
        return None
    _require(isinstance(value, dict), "icon must be an object with path and color")
    path, color = value.get("path"), value.get("color")
    _require(isinstance(path, str) and ICON_PATH.fullmatch(path), "icon: path is not valid")
    _require(isinstance(color, str) and ICON_COLOR.fullmatch(color), "icon: color is not valid")
    return {"path": path, "color": color}


def _credit(raw: Any, field: str = "credits") -> dict[str, Any]:
    _require(isinstance(raw, dict), f"{field}: an entry must be an object")
    source, licence, url = raw.get("source"), raw.get("licence", ""), raw.get("url", "")
    named = isinstance(source, str) and 0 < len(source.strip()) <= CREDIT_TEXT_MAX
    _require(named, f"{field}: source must be a short text")
    licensed = isinstance(licence, str) and len(licence) <= CREDIT_TEXT_MAX
    _require(licensed, f"{field}: licence must be a short text")
    linked = isinstance(url, str) and (url == "" or CREDIT_URL.fullmatch(url))
    _require(linked and len(url) <= 2 * CREDIT_TEXT_MAX, f"{field}: url is not valid")
    what = _texts(raw.get("what"), f"{field}: what")
    return {"what": what, "source": source.strip(), "licence": licence.strip(), "url": url}


def _credits(raw: Any) -> tuple[dict[str, Any], ...]:
    """Return the sources a plugin names for its data (shown on the page Über of the settings)."""
    _require(isinstance(raw, list) and len(raw) <= MAX_CREDITS, "credits must be a short list")
    return tuple(_credit(entry) for entry in raw)


def _licenses(raw: Any) -> tuple[dict[str, Any], ...]:
    """Return origin and licence of pictures and data the plugin brings along.

    An entry is a credit (what it is, whose it is, licence, address) for a `file`: a file
    or folder of the plugin. Shown on the same page as the credits.
    """
    _require(isinstance(raw, list) and len(raw) <= MAX_CREDITS, "licenses must be a short list")
    entries = []
    for entry in raw:
        credit = _credit(entry, "licenses")
        file = entry.get("file")
        inside = isinstance(file, str) and declarations.INNER_PATH.fullmatch(file)
        _require(inside, "licenses: file must be a path inside the plugin")
        entries.append({"file": file, **credit})
    return tuple(entries)


def _strings(value: Any, pattern: re.Pattern[str], what: str) -> tuple[str, ...]:
    valid = isinstance(value, list) and all(
        isinstance(entry, str) and pattern.fullmatch(entry) for entry in value
    )
    _require(valid, f"{what} is not valid")
    return tuple(value)


def _settings(raw: Any) -> tuple[SettingSpec, ...]:
    try:
        return setting_specs.settings(raw)
    except SettingError as error:
        raise ManifestError(str(error)) from error


def _interval(raw: dict[str, Any], has_source: bool) -> int | None:
    interval = raw.get("interval_s")
    if not has_source:
        _require(interval is None, "interval_s is given but there is no source.py")
        return None
    if interval is None:
        return None  # called at the start, when its inputs change and when it says (`next_s`)
    whole = isinstance(interval, int) and not isinstance(interval, bool)
    if not whole or not MIN_INTERVAL_S <= interval <= MAX_INTERVAL_S:
        raise ManifestError(f"interval_s must be a whole number from {MIN_INTERVAL_S} to a year")
    return int(interval)


def _min_gap(raw: dict[str, Any], has_source: bool) -> int:
    gap = raw.get("min_gap_s")
    if gap is None:
        return 0
    _require(has_source, "min_gap_s is given but there is no source.py")
    whole = isinstance(gap, int) and not isinstance(gap, bool)
    _require(whole and 1 <= gap <= MAX_GAP_S, "min_gap_s must be a whole number up to a day")
    return int(gap)


def _declared(raw: dict[str, Any], manifest: Manifest) -> Manifest:
    """Add what the plugin declares beyond its settings (modules `declarations`, `listing`)."""
    optional = raw.get("network_optional", False)
    _require(isinstance(optional, bool), "network_optional must be true or false")
    own = any(field.network for spec in manifest.settings for field in spec.fields)
    _require(manifest.network or own or not optional, "network_optional needs hosts under network")
    secrets = {spec.key for spec in manifest.settings if spec.type == "secret"}
    try:
        return replace(
            manifest,
            uses=declarations.uses(raw.get("uses", [])),
            network_optional=optional,
            live_interval_s=declarations.live_interval(
                raw.get("live_interval_s"), manifest.interval_s, manifest.min_gap_s, manifest.detail
            ),
            reveals=declarations.reveals(raw.get("reveals", []), secrets),
            area=declarations.area(raw.get("area")),
            licenses=_licenses(raw.get("licenses", [])),
            **listing.fields(raw),
        )
    except (DeclarationError, ListingError) as error:
        raise ManifestError(str(error)) from error


def parse_manifest(raw: Any, directory_name: str, has_source: bool) -> Manifest:
    """Check the content of a `plugin.json`. Raises ManifestError naming the first fault."""
    _require(isinstance(raw, dict), "the description must be a JSON object")
    api = raw.get("api")
    _require(api == PLUGIN_API_VERSION, f"plugin interface {api!r} is not supported")
    identifier = raw.get("id")
    _require(isinstance(identifier, str) and ID.fullmatch(identifier), "id is not valid")
    _require(identifier == directory_name, "id must equal the name of the directory")
    version = raw.get("version")
    _require(isinstance(version, str) and VERSION.fullmatch(version), "version is not valid")
    _require(isinstance(raw.get("detail", False), bool), "detail must be true or false")
    _require(isinstance(raw.get("shipped", True), bool), "shipped must be true or false")
    manifest = Manifest(
        id=identifier,
        name=_texts(raw.get("name"), "name"),
        version=version,
        interval_s=_interval(raw, has_source),
        min_gap_s=_min_gap(raw, has_source),
        regions=_strings(raw.get("regions", []), REGION, "regions"),
        network=_strings(raw.get("network", []), HOST, "network"),
        uses=(),
        detail=bool(raw.get("detail", False)),
        shipped=raw.get("shipped", True),
        settings=_settings(raw.get("settings", [])),
        summary=_optional_texts(raw.get("summary"), "summary"),
        notice=_optional_texts(raw.get("notice"), "notice"),
        icon=_icon(raw.get("icon")),
        has_source=has_source,
        credits=_credits(raw.get("credits", [])),
        messages=_messages(raw.get("messages", {})),
    )
    return _declared(raw, manifest)


def load_manifest(directory: Path) -> Manifest:
    """Read and check the description in a plugin directory. Raises ManifestError."""
    path = directory / FILE_NAME
    try:
        too_large = path.stat().st_size > MAX_BYTES
        raw = None if too_large else json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ManifestError(f"the description cannot be read: {error.strerror}") from error
    except (ValueError, RecursionError) as error:  # RecursionError: nested deeper than Python goes
        raise ManifestError("the description is not valid JSON") from error
    _require(not too_large, "the description is too large")
    return parse_manifest(raw, directory.name, (directory / SOURCE_NAME).is_file())
