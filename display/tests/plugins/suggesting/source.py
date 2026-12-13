"""Data part of the test plugin `suggesting`: a search that makes suggestions (`browse`).

Asked with an empty query it suggests three invented sources, each with a second line
(`note`). A query keeps those whose name holds it. The stand-in service of the display
(display/tests/mock_settings.py) gives the same answers.
"""

from __future__ import annotations

from typing import Any

SUGGESTIONS = (
    {"value": "north", "label": "Nordblatt", "note": "Deutsch, für Deutschland"},
    {"value": "coast", "label": "Küstenbote", "note": "Deutsch, nur privater Gebrauch"},
    {"value": "world", "label": "World Courier", "note": "Englisch"},
)


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the chosen sources as the data: the plugin has nothing of its own to show."""
    return {"data": {"sources": request["settings"].get("sources", [])}}


def search(request: dict[str, Any]) -> dict[str, Any]:
    """Return the suggestions for an empty query, else those whose name holds the query."""
    query = str(request["query"]).lower()
    return {"results": [hit for hit in SUGGESTIONS if query in hit["label"].lower()]}
