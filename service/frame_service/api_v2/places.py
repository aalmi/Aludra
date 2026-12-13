"""Searching a place by name (Open-Meteo geocoding), for both API versions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from .. import net

if TYPE_CHECKING:
    from ..app import App

MAX_RESULTS = 6


def _number(value: Any) -> float | None:
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    return float(value) if is_number else None


def search_places(app: App, query: str) -> list[dict[str, Any]]:
    """Return up to six places matching the query. Raises one of net.FETCH_ERRORS.

    Every result has `name`, `region` (state and country, without parts that repeat the
    name, may be '') and `lat`/`lon` (numbers, or None if the source gave none).
    """
    language = app.settings.core()["language"]
    options = {"count": MAX_RESULTS, "language": language, "format": "json", "name": query}
    answer = net.get_json(f"{app.paths.sources.place_search}?{urlencode(options)}")
    # Without a match the source leaves `results` out. Any other shape is no answer.
    results = (answer.get("results") or []) if isinstance(answer, dict) else None
    if not isinstance(results, list):
        raise ValueError("the place search answered in an unknown shape")
    places = []
    for found in (entry for entry in results[:MAX_RESULTS] if isinstance(entry, dict)):
        name = str(found.get("name", ""))
        parts = [found.get("admin1"), found.get("country")]
        region = ", ".join(str(part) for part in parts if part and part != name)
        places.append(
            {
                "name": name,
                "region": region,
                "lat": _number(found.get("latitude")),
                "lon": _number(found.get("longitude")),
            }
        )
    return places
