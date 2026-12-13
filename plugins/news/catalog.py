"""The news sources the user can choose: `sources.json`, checked, ordered by country and language.

An operator (tagesschau, ANSA ...) names its terms once. Each of its sources is one feed or one
section of its interface, with the language, the countries and the category of its news. Only the
five sources of before the list carry `legacy`: only they may have terms judged `unclear`.
Every other one needs a verdict that allows its text, and its pictures as well where it shows
them. Pictures on terms that do not clearly allow them stay only with the three operators the
owner chose on 08.12.2026 (`LEGACY_PICTURES`): heise and France 24 show text only since.
"""

from __future__ import annotations

import datetime
import functools
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FILE = Path(__file__).with_name("sources.json")
CATEGORIES = ("headlines", "world", "business", "tech", "sports", "science", "regional")
READERS = ("feed", "tagesschau")
ORDERS = (None, "breaking_first", "finance_first")
ALLOWING = ("allowed", "allowed_with_condition")
VERDICTS = (*ALLOWING, "unclear", "not_allowed")
LANGUAGES = ("de", "en", "es", "it", "fr", "ar")
IDENTIFIER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
COUNTRY = re.compile(r"[A-Z]{2}")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
# A host name as `network` of plugin.json names it: labels of letters, digits and hyphens.
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
HOST = re.compile(rf"(?=.{{1,253}}$){LABEL}(?:\.{LABEL})+")
# The old operators that keep their pictures although their terms do not clearly allow them
# (decision of the owner, 08.12.2026). Every other operator needs picture terms that allow them.
LEGACY_PICTURES = ("tagesschau", "bbc")
# Feeds of news are far smaller. A source that sends more is refused rather than read.
LIMIT_BYTES_MAX = 4_000_000
LIMIT_BYTES_MIN = 10_000
ITEMS_MAX = 10
# What one item may hold of headline and text together (feeds.py cuts each before).
CHARS_MAX = 600
CHARS_MIN = 40
NAME_LENGTH = 60
ATTRIBUTION_LENGTH = 120


class CatalogError(ValueError):
    """`sources.json` breaks a rule. The message names the entry and the rule."""


@dataclass(frozen=True)
class Operator:
    """Who runs one or more sources, with the terms that bind them all."""

    id: str
    name: str
    legacy: bool
    pictures: bool
    hosts: tuple[str, ...]
    hourly_limit: int | None
    attribution: str | None
    terms: dict[str, Any]
    note: dict[str, str]


@dataclass(frozen=True)
class Source:
    """One feed or section the user can choose, and how it is read."""

    id: str
    operator: Operator
    site: str
    reader: str
    address: str
    language: str
    countries: tuple[str, ...]
    category: str
    max_items: int
    limit_bytes: int
    max_chars: int | None
    order: str | None
    label: dict[str, str] | None
    link_filter: str | None


def _require(condition: object, message: str) -> None:
    if not condition:
        raise CatalogError(message)


def _texts(raw: Any, where: str) -> dict[str, str]:
    """Return a text per language of the frame, each one present and not empty."""
    _require(isinstance(raw, dict), f"{where} must name a text per language")
    complete = all(isinstance(raw.get(code), str) and raw[code].strip() for code in LANGUAGES)
    _require(complete, f"{where} needs a text in each of {', '.join(LANGUAGES)}")
    return {code: raw[code] for code in LANGUAGES}


def _text(raw: Any, length: int, where: str) -> str:
    """Return a text that must be there: not empty, at most `length` characters."""
    valid = isinstance(raw, str) and raw.strip() != "" and len(raw) <= length
    _require(valid, f"{where} is missing, empty or too long")
    return str(raw)


def _day(raw: Any, where: str) -> str:
    """Return the day the terms were read: a day of the calendar.

    Whether it lies in the past is checked by the tests (`tests/test_catalog.py`), not here: a
    device whose clock is not set yet would otherwise refuse the whole catalog.
    """
    _require(isinstance(raw, str) and DAY.fullmatch(raw), f"{where}: no day of reading")
    try:
        datetime.date.fromisoformat(str(raw))
    except ValueError:
        raise CatalogError(f"{where}: {raw} is no day of the calendar") from None
    return str(raw)


def _optional_text(raw: Any, length: int, where: str) -> str | None:
    if raw is None:
        return None
    _require(isinstance(raw, str) and 0 < len(raw) <= length, f"{where} is too long or empty")
    return str(raw)


def _number(raw: Any, low: int, high: int, where: str) -> int:
    valid = isinstance(raw, int) and not isinstance(raw, bool) and low <= raw <= high
    _require(valid, f"{where} must be a whole number from {low} to {high}")
    return int(raw)


def _terms(raw: Any, key: str, legacy: bool, pictures: bool) -> dict[str, Any]:
    """Check the reading of the terms. Only the old sources may stand on `unclear`."""
    where = f"operator {key}"
    _require(isinstance(raw, dict), f"{where}: terms are missing")
    verdict, of_pictures = raw.get("verdict"), raw.get("pictures")
    _require(verdict in VERDICTS and of_pictures in VERDICTS, f"{where}: unknown verdict")
    _require(verdict != "not_allowed", f"{where}: a source whose text is not allowed")
    _require(legacy or verdict in ALLOWING, f"{where}: a new source needs terms that allow it")
    kept = legacy and key in LEGACY_PICTURES
    allows_pictures = kept or not pictures or of_pictures in ALLOWING
    _require(allows_pictures, f"{where}: pictures are shown without terms that allow them")
    read = raw.get("read")
    if not (legacy and read is None):
        _day(read, where)
    address = raw.get("address")
    https = isinstance(address, str) and address.startswith("https://")
    _require(https or (legacy and address is None), f"{where}: no address of the terms")
    _require(isinstance(raw.get("private_only"), bool), f"{where}: private_only is missing")
    _require(isinstance(raw.get("section"), str), f"{where}: section is missing")
    return dict(raw)


def _operator(key: str, raw: Any) -> Operator:
    where = f"operator {key}"
    _require(IDENTIFIER.fullmatch(key) and isinstance(raw, dict), f"{where}: not an operator")
    legacy, pictures = raw.get("legacy", False), raw.get("pictures")
    _require(isinstance(legacy, bool) and isinstance(pictures, bool), f"{where}: legacy, pictures")
    hosts = raw.get("hosts")
    valid_hosts = isinstance(hosts, list) and hosts and all(HOST.fullmatch(str(h)) for h in hosts)
    _require(valid_hosts, f"{where}: hosts must be a list of host names")
    limit = raw.get("hourly_limit")
    return Operator(
        id=key,
        name=_text(raw.get("name"), NAME_LENGTH, f"{where}: name"),
        legacy=legacy,
        pictures=pictures,
        hosts=tuple(hosts),
        hourly_limit=None if limit is None else _number(limit, 1, 3600, f"{where}: hourly_limit"),
        attribution=_optional_text(raw.get("attribution"), ATTRIBUTION_LENGTH, where),
        terms=_terms(raw.get("terms"), key, legacy, pictures),
        note=_texts(raw.get("note"), f"{where}: note"),
    )


def _address(raw: Any, hosts: tuple[str, ...], where: str) -> str:
    """Return the address of a source: https, on a host its operator names."""
    _require(isinstance(raw, str) and raw.startswith("https://"), f"{where}: address not https")
    host = str(raw)[len("https://") :].split("/", 1)[0]
    _require(host in hosts, f"{where}: host {host} is not one of its operator")
    return str(raw)


def _source(raw: Any, operators: dict[str, Operator]) -> Source:
    _require(isinstance(raw, dict), "a source must be an object")
    identifier = raw.get("id")
    _require(isinstance(identifier, str) and IDENTIFIER.fullmatch(identifier), "a source id")
    where = f"source {identifier}"
    operator = operators.get(raw.get("operator", ""))
    if operator is None:
        raise CatalogError(f"{where}: unknown operator")
    countries = raw.get("countries")
    valid = isinstance(countries, list) and all(COUNTRY.fullmatch(str(c)) for c in countries)
    _require(valid, f"{where}: countries must be codes like DE")
    for key, allowed in (("reader", READERS), ("language", LANGUAGES), ("category", CATEGORIES)):
        _require(raw.get(key) in allowed, f"{where}: {key} must be one of {allowed}")
    _require(raw.get("order") in ORDERS, f"{where}: unknown order")
    max_chars = raw.get("max_chars")
    return Source(
        id=identifier,
        operator=operator,
        site=_text(raw.get("site"), NAME_LENGTH, f"{where}: site"),
        reader=raw["reader"],
        address=_address(raw.get("address"), operator.hosts, where),
        language=raw["language"],
        countries=tuple(countries),
        category=raw["category"],
        max_items=_number(raw.get("max_items"), 1, ITEMS_MAX, f"{where}: max_items"),
        limit_bytes=_number(raw.get("limit_bytes"), LIMIT_BYTES_MIN, LIMIT_BYTES_MAX, where),
        max_chars=None if max_chars is None else _number(max_chars, CHARS_MIN, CHARS_MAX, where),
        order=raw.get("order"),
        label=None if raw.get("label") is None else _texts(raw["label"], f"{where}: label"),
        link_filter=_optional_text(raw.get("link_filter"), NAME_LENGTH, f"{where}: link_filter"),
    )


def check(document: Any) -> tuple[Source, ...]:
    """Return the sources of a catalog document in its order. Raises CatalogError."""
    _require(isinstance(document, dict), "the catalog must be an object")
    raw_operators, raw_sources = document.get("operators"), document.get("sources")
    _require(isinstance(raw_operators, dict) and isinstance(raw_sources, list), "two sections")
    operators = {key: _operator(key, raw) for key, raw in raw_operators.items()}
    sources = tuple(_source(raw, operators) for raw in raw_sources)
    identifiers = [source.id for source in sources]
    _require(len(set(identifiers)) == len(identifiers), "a source id is given twice")
    used = {source.operator.id for source in sources}
    _require(used == set(operators), "an operator without a source")
    return sources


@functools.cache
def sources() -> tuple[Source, ...]:
    """Return the sources of `sources.json`, checked once per run of the data part."""
    return check(json.loads(FILE.read_text(encoding="utf-8")))


def by_id() -> dict[str, Source]:
    """Return the sources by their id."""
    return {source.id: source for source in sources()}


def ordered(country: object, language: object) -> list[Source]:
    """Return the sources for the country of the frame first, then those in its language."""

    def rank(source: Source) -> int:
        if country in source.countries:
            return 0
        return 1 if source.language == language else 2

    return sorted(sources(), key=rank)
