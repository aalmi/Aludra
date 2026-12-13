"""The search of the setting `sources`: the catalog for the country and language of the frame.

With an empty text (`browse`) every source is suggested: those for the country of the frame
first, then those in its language, then the others. Each one has a second line with the
language of its news and a word on its terms. A text finds a source by its name, its section,
its site and the name of its language ("Italienisch").

The service takes at most 50 results (`RESULTS_MAX`). The catalog holds fewer sources, so
browsing never leaves one out, and `tests/test_suggestions.py` fails before it grows past that.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import catalog
from .catalog import Source

SETTING = "sources"
MAX_QUERY_LENGTH = 40
RESULTS_MAX = 50
TEXTS = Path(__file__).with_name("texts")
# The words of a language the plugin has no texts in.
FALLBACK_LANGUAGE = "en"


def search(request: dict[str, Any]) -> dict[str, Any]:
    """Return the sources matching `request["query"]`, all of them for an empty one."""
    if request["key"] != SETTING:
        raise ValueError("this setting has no search")
    context = request.get("context")
    context = context if isinstance(context, dict) else {}
    language = context.get("language")
    language = language if language in catalog.LANGUAGES else FALLBACK_LANGUAGE
    words = _words(language)
    query = str(request["query"]).strip()[:MAX_QUERY_LENGTH].casefold()
    found = []
    for source in catalog.ordered(context.get("country"), context.get("language")):
        hit = _hit(source, words, language)
        language_name = words["languages"][source.language]
        if query in f"{hit['label']} {source.site} {language_name}".casefold():
            found.append(hit)
    return {"results": found[:RESULTS_MAX]}


def _words(language: str) -> dict[str, Any]:
    """Return the texts of the plugin in a language of the frame (`language` is one of them)."""
    words: dict[str, Any] = json.loads((TEXTS / f"{language}.json").read_text(encoding="utf-8"))
    return words


def _hit(source: Source, words: dict[str, Any], language: str) -> dict[str, str]:
    """Return a suggestion: the id, "tagesschau, Sport" and "Deutsch." with a word on the terms."""
    section = source.label[language] if source.label else words["categories"][source.category]
    label = words["sourceLabel"].replace("{source}", source.operator.name)
    note = words["sourceNote"].replace("{language}", words["languages"][source.language])
    return {
        "value": source.id,
        "label": label.replace("{section}", section),
        "note": note.replace("{terms}", source.operator.note[language]),
    }
