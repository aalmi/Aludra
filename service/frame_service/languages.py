"""The languages the frame speaks: `languages.json`, one entry per language.

An entry names the language in its own words (`name`), its writing direction (`direction`:
`ltr` or `rtl`), its digits (`numbering`: `latn`, or `arab` for ٠١٢٣٤٥٦٧٨٩), how it counts
(`plural`: the family of its plural forms, see `PLURAL_FORMS`) and how its clock counts the
hours (`clock`: `country` as the country of the frame does, `24` always 24). The first entry is
the source language: every text exists in it, and it is the default. A language is added by an
entry here and one file per part with its texts (docs/translations.md), and `./check` says what
is missing.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

FILE = Path(__file__).with_name("languages.json")
# The names of all languages a plugin may name for its content (`content_languages`).
NAMES_FILE = Path(__file__).with_name("language_names.json")
# The plural forms a language of each family needs (the categories of Unicode CLDR).
PLURAL_FORMS = {
    "one_other": ("one", "other"),
    "one_below_two": ("one", "other"),
    "arabic": ("zero", "one", "two", "few", "many", "other"),
}


@cache
def shipped() -> tuple[dict[str, Any], ...]:
    """Return the entries of the file in its order."""
    entries: list[dict[str, Any]] = json.loads(FILE.read_text(encoding="utf-8"))
    return tuple(entries)


def codes() -> tuple[str, ...]:
    """Return the codes of the languages, the source language first."""
    return tuple(entry["code"] for entry in shipped())


def source() -> str:
    """Return the code of the source language, which is the default."""
    return codes()[0]


def localized(texts: Mapping[str, str], language: str) -> str:
    """Return the text for a language from {language: text}.

    Otherwise the English one, otherwise the one of the source language, otherwise the first.
    """
    found = texts.get(language) or texts.get("en") or texts.get(source())
    return found or next(iter(texts.values()), "")


@cache
def _names_of_languages() -> dict[str, dict[str, str]]:
    """Return the names of every language of ISO 639-1 per language of the frame (read once)."""
    names: dict[str, dict[str, str]] = json.loads(NAMES_FILE.read_text(encoding="utf-8"))
    return names


def name_of(code: str, language: str) -> str:
    """Return the name of a language (ISO 639-1) in the language of the frame.

    The names are those of Unicode CLDR (`language_names.json`, written by
    `build/cldr-names.mjs`). An unknown code is its own name.
    """
    names = _names_of_languages().get(code)
    return localized(names, language) if names else code
