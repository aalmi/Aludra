"""The texts of the plugin for the data part, from the same files the display reads them from.

One file per language (texts/<language>.json), German the source. A text a language lacks is
taken in English, else in German, as the display does it (Words of the frame).
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any

TEXTS = Path(__file__).with_name("texts")
SOURCE_LANGUAGE = "de"
FALLBACK_LANGUAGE = "en"
LANGUAGE = re.compile(r"[a-z]{2,3}")


def _texts(language: str) -> dict[str, Any]:
    """Return the texts of one language, empty for a language the plugin does not bring."""
    file = TEXTS / f"{language}.json"
    if not LANGUAGE.fullmatch(language) or not file.is_file():
        return {}
    texts = json.loads(file.read_text(encoding="utf-8"))
    return texts if isinstance(texts, dict) else {}


@functools.cache
def word(name: str, language: str) -> str:
    """Return the text `name` in a language, else in English, else in German."""
    for wanted in (language, FALLBACK_LANGUAGE, SOURCE_LANGUAGE):
        text = _texts(wanted).get(name)
        if isinstance(text, str):
            return text
    raise KeyError(name)
