"""Where a plugin stands in the list of the settings and what its content covers.

The group under "Weltweit" (`category`), the languages of its content when they do not follow
the language of the frame (`content_languages`), a short restriction for its label (`coverage`)
and the countries a worldwide plugin has sources of its own for (`source_countries`). Each
function checks one of these fields of a `plugin.json` and raises `ListingError` naming the
fault. All four are optional. The contract is docs/plugins.md.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

CATEGORIES = ("time_weather", "news_money", "home", "other")
DEFAULT_CATEGORY = "other"
MAX_CONTENT_LANGUAGES = 12
# Short enough for the label of a row: "Nur US-Börsen".
COVERAGE_MAX = 60
# More than ISO 3166 has countries: the limit only keeps out a list without end.
MAX_SOURCE_COUNTRIES = 250
LANGUAGE = re.compile(r"[a-z]{2}")  # ISO 639-1
COUNTRY = re.compile(r"[A-Z]{2}")  # ISO 3166, as under `regions`
LINE_BREAKS = ("\u2028", "\u2029")


class ListingError(ValueError):
    """A field of a plugin for the list of the settings is not valid. The message says why."""


def _require(condition: object, message: str) -> None:
    if not condition:
        raise ListingError(message)


def _codes(raw: Any, pattern: re.Pattern[str], most: int, what: str) -> tuple[str, ...]:
    """Return a list of codes of one form, each once."""
    valid = isinstance(raw, list) and all(
        isinstance(code, str) and pattern.fullmatch(code) for code in raw
    )
    _require(valid, f"{what} must be a list of codes like {pattern.pattern}")
    _require(len(raw) <= most, f"{what} may name at most {most}")
    _require(len(set(raw)) == len(raw), f"{what} names a code twice")
    return tuple(raw)


def category(raw: Any) -> str:
    """Return the group under "Weltweit" the plugin is listed in."""
    if raw is None:
        return DEFAULT_CATEGORY
    _require(raw in CATEGORIES, f"category must be one of {', '.join(CATEGORIES)}")
    return str(raw)


def content_languages(raw: Any) -> tuple[str, ...]:
    """Return the languages of the content, empty if it follows the language of the frame."""
    if raw is None:
        return ()
    return _codes(raw, LANGUAGE, MAX_CONTENT_LANGUAGES, "content_languages")


def _line(text: Any) -> bool:
    """Tell whether a text is one line: no control character, no separator of lines or paragraphs.

    Other invisible signs stay allowed: French needs U+00A0 and U+202F, Arabic marks of direction.
    """
    return isinstance(text, str) and not any(
        unicodedata.category(sign) == "Cc" or sign in LINE_BREAKS for sign in text
    )


def coverage(raw: Any) -> dict[str, str]:
    """Return the short restriction per language ("Nur US-Börsen"), empty without one."""
    if raw is None:
        return {}
    _require(isinstance(raw, dict) and raw, "coverage must be an object of texts per language")
    texts = {}
    for language, text in raw.items():
        known = isinstance(language, str) and LANGUAGE.fullmatch(language)
        _require(known, f"coverage: {language!r} is no code like {LANGUAGE.pattern}")
        _require(_line(text) and text.strip(), f"coverage: the text for {language} is not valid")
        texts[language] = text.strip()
        short = len(texts[language]) <= COVERAGE_MAX
        _require(
            short, f"coverage: the text for {language} has more than {COVERAGE_MAX} characters"
        )
    return texts


def source_countries(raw: Any) -> tuple[str, ...]:
    """Return the countries a worldwide plugin has sources of its own for."""
    if raw is None:
        return ()
    return _codes(raw, COUNTRY, MAX_SOURCE_COUNTRIES, "source_countries")


def fields(raw: dict[str, Any]) -> dict[str, Any]:
    """Return the four fields of a description, checked, by their names in `Manifest`."""
    return {
        "category": category(raw.get("category")),
        "content_languages": content_languages(raw.get("content_languages")),
        "coverage": coverage(raw.get("coverage")),
        "source_countries": source_countries(raw.get("source_countries")),
    }
