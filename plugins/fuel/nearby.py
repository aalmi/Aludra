"""Remembers the stations of the last fetch in a file, so that the search asks nobody.

The search for the favourite station runs with every letter typed. The source allows a
request a minute at most. The search therefore only reads what `fetch` has written.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from . import tankerkoenig, words

FILE_NAME = "stations.json"
# One name for the unfinished file: a run ended in the middle of writing (the time limit of the
# service) leaves it, and the next run writes over it instead of leaving one more behind.
TEMPORARY_NAME = f".{FILE_NAME}.new"
MAX_REMEMBERED = 400
MAX_RESULTS = 12
LABEL_LENGTH = 120


def remember(
    files_dir: Path, query: dict[str, Any], stations: list[dict[str, Any]], language: str
) -> None:
    """Write the stations found for a place and radius, completely or not at all."""
    entries = [
        {"value": station["id"], "label": label(station, language)}
        for station in stations[:MAX_REMEMBERED]
    ]
    target = files_dir / FILE_NAME
    temporary = target.with_name(TEMPORARY_NAME)  # one run of the plugin at a time
    try:
        with temporary.open("w", encoding="utf-8") as file:
            json.dump({"query": query, "entries": entries}, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(target)
    except OSError as error:
        # The prices do not depend on this file. Only the search has nothing to offer then.
        # Standard output ends up in the log of the service.
        print(f"fuel: stations not remembered for the search: {error}")
        temporary.unlink(missing_ok=True)


def matching(files_dir: Path, query: dict[str, Any], text: str) -> list[dict[str, str]] | None:
    """Return the remembered stations whose label holds every word of the text, nearest first.

    None means that nothing is remembered for this place and radius (yet).
    """
    try:
        document = json.loads((files_dir / FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # Handled: no file or a damaged one is the same as nothing remembered.
        return None
    if not isinstance(document, dict) or document.get("query") != query:
        return None
    entries = document.get("entries")
    words = text.casefold().split()
    found = [
        entry
        for entry in (entries if isinstance(entries, list) else [])
        if _is_entry(entry) and all(word in entry["label"].casefold() for word in words)
    ]
    return found[:MAX_RESULTS]


def label(station: dict[str, Any], language: str) -> str:
    """Return the line that names a station in the settings: "ARAL, Musterstraße 1, Berlin".

    Brand, street and place are content of the source. Only a station without a name gets one
    from the texts of the plugin, in the language of the frame.
    """
    name = station["brand"] or station["name"] or words.word("unnamed", language)
    parts = [name, station["street"], station["place"]]
    return ", ".join(part for part in parts if part)[:LABEL_LENGTH]


def _is_entry(entry: Any) -> bool:
    return (
        isinstance(entry, dict)
        and set(entry) == {"value", "label"}
        and isinstance(entry["label"], str)
        and isinstance(entry["value"], str)
        and tankerkoenig.STATION_ID.fullmatch(entry["value"]) is not None
    )
