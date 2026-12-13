"""The countries a frame can stand in: their names, those to offer first and the one to suggest.

The names are those of Unicode CLDR in every language of the frame (`countries.json`, written by
`build/cldr-names.mjs`), because the tablet cannot form names in foreign languages itself.
Whoever wants other names changes them there and nowhere else: every name the
service hands out comes through `name`.
"""

from __future__ import annotations

import json
import unicodedata
import zoneinfo
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import journal, languages

if TYPE_CHECKING:  # settings.py checks the country here: no import of the plugins at run time
    from .plugins.manifest import Manifest

FILE = Path(__file__).with_name("countries.json")
ZONE_TABLE = "zone.tab"
ZONE_COLUMNS = 3  # country, coordinates, name, and optionally a comment
# zone.tab holds some 20 kB. A file far larger is no table of zones.
ZONE_TABLE_MAX = 256 * 1024
# The country a language of the frame suggests when the time zone says nothing. Arabic is spoken
# in too many countries to suggest one.
BY_LANGUAGE = {"de": "DE", "en": "US", "es": "ES", "it": "IT", "fr": "FR"}


@cache
def _names() -> dict[str, dict[str, str]]:
    """Return the names of every country per language of the frame (read once)."""
    names: dict[str, dict[str, str]] = json.loads(FILE.read_text(encoding="utf-8"))
    return names


def codes() -> tuple[str, ...]:
    """Return the codes of all countries of ISO 3166."""
    return tuple(_names())


def name(code: str, language: str) -> str:
    """Return the name of a country in the language of the frame. An unknown code is its own."""
    names = _names().get(code)
    return languages.localized(names, language) if names else code


def _order(text: str) -> str:
    """Return a key that sorts Ägypten with the A and Émirats with the E."""
    parts = unicodedata.normalize("NFD", text)
    return "".join(part for part in parts if not unicodedata.combining(part)).casefold()


def listed(found: Iterable[str], language: str) -> list[dict[str, str]]:
    """Return the known countries among `found` as {"code", "name"}, sorted by name."""
    known = set(_names())
    entries = [{"code": code, "name": name(code, language)} for code in set(found) & known]
    return sorted(entries, key=lambda entry: (_order(entry["name"]), entry["code"]))


def offered(manifests: Iterable[Manifest], language: str) -> list[dict[str, str]]:
    """Return the countries a plugin is made for (`regions`) or has sources for, sorted."""
    found = [code for manifest in manifests for code in manifest.regions]
    found += [code for manifest in manifests for code in manifest.source_countries]
    return listed(found, language)


def _zone_country(zone: str) -> str | None:
    """Return the country `zone.tab` names for a time zone, None without the file or the zone."""
    for directory in zoneinfo.TZPATH:
        try:
            with (Path(directory) / ZONE_TABLE).open(encoding="utf-8") as file:
                text = file.read(ZONE_TABLE_MAX + 1)
        except (OSError, UnicodeDecodeError) as error:
            journal.note(f"read {ZONE_TABLE}", error, missing_ok=True)
            continue
        if len(text) > ZONE_TABLE_MAX:
            journal.log(f"{ZONE_TABLE} in {directory} is too large, ignored")
            continue
        rows = (line.split("\t") for line in text.splitlines() if not line.startswith("#"))
        return next((row[0] for row in rows if len(row) >= ZONE_COLUMNS and row[2] == zone), None)
    return None


def suggested(chosen: dict[str, Any], language: str) -> str | None:
    """Return the country to suggest at the first start, None if there is none.

    `chosen` is what the user set among the core settings (without the defaults): a time zone
    counts only if the user chose it, the default says nothing about where the frame stands.
    """
    zone = chosen.get("time_zone")
    country = _zone_country(zone) if isinstance(zone, str) else None
    if country in _names():
        return country
    return BY_LANGUAGE.get(language)
