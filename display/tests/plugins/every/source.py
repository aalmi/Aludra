"""Data part of the test plugin `every`: lets the real service answer its two searches.

The tests of the display ask a stand-in service (display/tests/mock_settings.py), the tests of
the remote page the real one. Both give the same answers to the same queries, so that the two
surfaces can be checked against the same expectations.
"""

from __future__ import annotations

from typing import Any

QUERY_WITHOUT_HITS, QUERY_SETUP, QUERY_SOURCE_DOWN = "xyz", "setup", "offline"
SETUP_SENTENCE = "Bitte zuerst den Zugangsschlüssel eintragen."


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the settings as the data: the plugin has nothing of its own to show."""
    return {"data": {"motto": request["settings"].get("motto", "")}}


def search(request: dict[str, Any]) -> dict[str, Any]:
    """Return two invented hits for a query, or what the special queries stand for.

    Raises:
        ConnectionError: The query is the one that stands for a source out of reach.
    """
    query = str(request["query"])
    if query == QUERY_WITHOUT_HITS:
        return {"results": []}
    if query == QUERY_SETUP:
        return {"setup": SETUP_SENTENCE}
    if query == QUERY_SOURCE_DOWN:
        raise ConnectionError("the source of the test plugin is out of reach")
    stem = query[:4].upper()
    return {
        "results": [
            {"value": stem, "label": f"{query.capitalize()} Energie"},
            {"value": f"{stem}2", "label": f"{query.capitalize()} Logistik"},
        ]
    }
