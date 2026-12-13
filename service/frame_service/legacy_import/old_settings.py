"""What the files of the first version said, as the documents of today.

Version 1 kept everything in `einstellungen.txt` (29 lines `key=value`, German keys, every
value text), the stock key and the names of the shares in `aktien.json`, and the Wi-Fi
credentials in `wlan.txt`. The service that followed added `frame.json` for the plugins
and the settings the text file had no line for, and for a while carried every change from
one to the other. Where `frame.json` holds a value it is the newer one and wins. The files
of version 1 fill in what it lacks.

Dropped on purpose: `grafik`. It switched the graphics acceleration of the browser that
showed version 1. Nothing reads it any more.

This module names the six widgets of version 1. It is the one place that may: it turns the
past into the neutral form (`plugins.<id>`) the core works with.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .. import known_networks, settings
from ..card_files import network_of

YES_NO = {"ja": True, "nein": False}
DIGITS = re.compile(r"[0-9]{1,18}")
# Version 1 key -> (key of today, how to turn the text into the value).
FITS = {"einpassen": "contain", "fuellen": "cover"}
SIDES = {"rechts": "right", "links": "left"}
SWITCHES = {
    "zufall": "shuffle",
    "uebergang": "transition",
    "bildinfo": "caption",
    "nacht_an": "night_enabled",
}
NUMBERS = {
    "dauer": ("interval_s", settings.INTERVAL_S),
    "helligkeit": ("brightness", settings.BRIGHTNESS),
}
WORDS = {"anpassung": ("fit", FITS), "spalte_seite": ("bar_side", SIDES)}
TIMES = {"nacht_von": "night_from", "nacht_bis": "night_until"}
MAIN = {
    "fotos": "photos",
    "uhr": "clock",
    "wetter": "weather",
    "aktien": "stocks",
    "news": "news",
    "muell": "waste",
    "himmel": "sky",
}
# Plugin -> its switch in version 1, and whether it was on without a line in the file.
WIDGETS = {
    "clock": ("uhr", True),
    "weather": ("wetter", True),
    "sky": ("himmel", False),
    "news": ("nachrichten", False),
    "stocks": ("aktien", False),
    "waste": ("muell", False),
}
CATEGORIES = {
    "schlagzeilen": "headlines",
    "tech": "tech",
    "boerse": "markets",
    "arabisch": "arabic",
    "sport": "sports",
    "welt": "world",
    "wissen": "science",
    "nrw": "regional",
}
# The category `nrw` named a German state. In the plugin the state is a setting of its own.
REGIONAL, REGION_OF_VERSION_1 = "nrw", "nw"
CURRENCIES = ("eur", "usd")
SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")
STREET_ID = re.compile(r"[0-9]{1,12}")
# Where version 1 kept the photos: the stored name of the pinned photo starts with one of these.
INTERNAL_PHOTOS, CARD = "/srv/fotorahmen/fotos", "/fotos"
FRAME_CORE = ("main", "country", "language", "place_names", "place_names_service")

Values = Mapping[str, str]


def _clamped(text: str, allowed: range) -> int | None:
    """Return a number of the file within its limits, as version 1 read it."""
    return max(allowed[0], min(allowed[-1], int(text))) if DIGITS.fullmatch(text) else None


def _place(values: Values) -> dict[str, Any] | None:
    try:
        position = {
            "lat": float(values.get("ort_lat", "")),
            "lon": float(values.get("ort_lon", "")),
        }
    except ValueError:
        return None  # one of the two is empty or no number: no place was set
    return {"name": values.get("ort_name", ""), **position}


def pinned_photo(stored: str) -> str:
    """Return the name of the pinned photo for '<intern|karte>:<absolute path>' of version 1."""
    kind, _, path = stored.partition(":")
    if kind == "intern" and path.startswith("/"):
        return "internal:" + path.rsplit("/", 1)[1]
    if kind == "karte" and path.startswith(CARD + "/"):
        return "card:" + path[len(CARD) + 1 :]
    return ""


def _core_candidates(values: Values) -> dict[str, Any]:
    """Return the core settings of the text file, converted but not yet checked."""
    found: dict[str, Any] = {}
    for old, new in SWITCHES.items():
        found[new] = YES_NO.get(values.get(old, ""))
    for old, (new, allowed) in NUMBERS.items():
        found[new] = _clamped(values.get(old, ""), allowed)
    for old, (new, words) in WORDS.items():
        found[new] = words.get(values.get(old, ""))
    for old, new in TIMES.items():
        found[new] = values.get(old)
    rotation = values.get("drehung", "")
    found["rotation"] = int(rotation) if DIGITS.fullmatch(rotation) else None
    found["place"] = _place(values)
    found["main"] = MAIN.get(values.get("haupt", ""))
    found["pinned_photo"] = pinned_photo(values.get("foto_fest", "")) or None
    return found


def _valid(candidates: Mapping[str, Any]) -> dict[str, Any]:
    """Return the candidates that are set and fit. A value that does not fit keeps its default."""
    good = {}
    for key, value in candidates.items():
        if value is None:
            continue
        try:
            good[key] = settings.checked(key, value)
        except ValueError:
            continue  # version 1 read such a line as "not set" too
    return good


def _symbols(values: Values, names: Mapping[str, Any]) -> list[dict[str, str]]:
    listed = [symbol for symbol in values.get("aktien_liste", "").upper().split(",") if symbol]
    unique = [symbol for symbol in dict.fromkeys(listed) if SYMBOL.fullmatch(symbol)]
    return [{"value": symbol, "label": str(names.get(symbol, ""))} for symbol in unique]


def _widget_settings(values: Values, names: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Return per plugin the settings version 1 held for its widget (only those that are set)."""
    news: dict[str, Any] = {"arabic": YES_NO.get(values.get("nachrichten_ar", ""), False)}
    category = values.get("news_kat", "")
    if category in CATEGORIES:
        news["category"] = CATEGORIES[category]
    if category == REGIONAL:
        news["region"] = REGION_OF_VERSION_1
    stocks: dict[str, Any] = {}
    if values.get("waehrung") in CURRENCIES:
        stocks["currency"] = values["waehrung"]
    symbols = _symbols(values, names)
    if symbols:
        stocks["symbols"] = symbols
    waste = {}
    street = values.get("muell_strasse", "")
    if STREET_ID.fullmatch(street):
        waste["street"] = {"value": street, "label": values.get("muell_name", "")}
    return {"news": news, "stocks": stocks, "waste": waste}


def _widgets(values: Values, names: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the plugins as the text file of version 1 set up its widgets."""
    chosen = _widget_settings(values, names)
    plugins = {}
    for identifier, (switch, usual) in WIDGETS.items():
        entry: dict[str, Any] = {"enabled": YES_NO.get(values.get(switch, ""), usual)}
        if chosen.get(identifier):
            entry["settings"] = chosen[identifier]
        plugins[identifier] = entry
    return plugins


def _dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _merged(old: dict[str, Any], newer: Any) -> dict[str, Any]:
    """Return one plugin: what `frame.json` holds wins, version 1 fills in the rest."""
    newer = _dict(newer)
    entry = {**old, **{key: value for key, value in newer.items() if key != "settings"}}
    chosen = {**_dict(old.get("settings")), **_dict(newer.get("settings"))}
    if chosen:
        entry["settings"] = chosen
    return entry


def converted(
    values: Values | None, frame: Mapping[str, Any], stocks: Mapping[str, Any], wifi: Values
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (settings document, secrets) for the content of the old files.

    `values`: the lines of `einstellungen.txt`, None if the widgets of version 1 are not
    to be assumed (no such file on a device that has a `frame.json`). The settings of the
    plugins still hold their secrets. `separated` takes them out.
    """
    core = _valid(_core_candidates(values)) if values is not None else {}
    core.update(_valid({key: _dict(frame.get("core")).get(key) for key in FRAME_CORE}))
    plugins = _widgets(values, _dict(stocks.get("namen"))) if values is not None else {}
    key = stocks.get("schluessel")
    if isinstance(key, str) and key:
        plugins.setdefault("stocks", {}).setdefault("settings", {})["key"] = key
    newer = _dict(frame.get("plugins"))
    merged = {
        name: _merged(plugins.get(name, {}), newer.get(name)) for name in {**plugins, **newer}
    }
    order = frame.get("order")
    document = {
        "core": core,
        "plugins": merged,
        "order": [name for name in order if isinstance(name, str)]
        if isinstance(order, list)
        else [],
    }
    network = network_of(wifi)  # the one network of version 1: the first known one
    known = known_networks.to_document([network] if network else [])
    return document, {"wifi": known, "plugins": {}}


def separated(
    document: dict[str, Any], secrets: dict[str, Any], secret_keys: Mapping[str, set[str]]
) -> None:
    """Move the secret settings of the plugins from the settings document into the secrets.

    `secret_keys` names them per plugin of this device. Of a plugin the device does not
    have, nothing is known: all of its settings are kept among the secrets, where the
    plugin finds them should it come back.
    """
    for name, entry in document["plugins"].items():
        chosen = _dict(entry.get("settings"))
        hidden = secret_keys.get(name, set(chosen))
        moved = {key: chosen.pop(key) for key in list(chosen) if key in hidden}
        if moved:
            secrets["plugins"][name] = moved
        if "settings" in entry:
            entry["settings"] = chosen
