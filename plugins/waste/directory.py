"""Lists the towns and streets of a waste calendar for the search, kept in files for a day."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from frame_kit import net

CACHE_S = 24 * 3600
CACHE_PREFIXES = ("towns-", "streets-")
LIST_LIMIT_BYTES = 2_000_000
MAX_RESULTS = 12
MAX_LABEL_LENGTH = 200
ENTRY_ID = re.compile(r"[0-9]{1,12}")


def towns(base_url: str, files_dir: Path) -> list[dict[str, str]]:
    """Return the towns of the calendar as search entries, sorted by name."""
    return _entries(f"{base_url}/orte", files_dir / f"towns-{_short_hash(base_url)}.json")


def streets(
    base_url: str, town_id: str, files_dir: Path, timeout_s: float = net.TIMEOUT_S
) -> list[dict[str, str]]:
    """Return the streets of a town as search entries, sorted by name."""
    cache = files_dir / f"streets-{_short_hash(base_url)}-{town_id}.json"
    return _entries(f"{base_url}/orte/{town_id}/strassen", cache, timeout_s)


def matching(entries: list[dict[str, str]], query: str) -> list[dict[str, str]]:
    """Return the entries for a query: names beginning with it first, then names containing it."""
    wanted = query.casefold()
    names = [(entry["label"].casefold(), entry) for entry in entries]
    beginning = [entry for name, entry in names if name.startswith(wanted)]
    containing = [entry for name, entry in names if wanted in name and not name.startswith(wanted)]
    return (beginning + containing)[:MAX_RESULTS]


def _short_hash(text: str) -> str:
    """Return a name part that tells the cache files of different calendars apart."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def _entries(url: str, cache: Path, timeout_s: float = net.TIMEOUT_S) -> list[dict[str, str]]:
    """Return the list at the address, from the cache file as long as that is fresh."""
    now = time.time()
    cached = _read_cache(cache, now)
    if cached:
        return cached
    answer = net.get_json(url, limit_bytes=LIST_LIMIT_BYTES, timeout_s=timeout_s)
    fetched = _read_entries(answer)
    if fetched:
        _write_cache(cache, fetched, now)
    return fetched


def _read_entries(answer: Any) -> list[dict[str, str]]:
    """Return the usable `{"id", "name"}` objects of an answer as `{"value", "label"}`.

    Raises:
        ValueError: The answer is not a list.
    """
    if not isinstance(answer, list):
        raise ValueError(f"list: expected a list, got {type(answer).__name__}")
    entries = []
    for item in answer:
        entry = _entry(item.get("id"), item.get("name")) if isinstance(item, dict) else None
        if entry is not None:
            entries.append(entry)
    return sorted(entries, key=lambda entry: entry["label"].casefold())


def _entry(entry_id: Any, name: Any) -> dict[str, str] | None:
    if isinstance(entry_id, bool) or not isinstance(entry_id, (int, str)):
        return None
    if not ENTRY_ID.fullmatch(str(entry_id)) or not isinstance(name, str) or not name.strip():
        return None
    return {"value": str(entry_id), "label": name.strip()[:MAX_LABEL_LENGTH]}


def _read_cache(cache: Path, now: float) -> list[dict[str, str]] | None:
    """Return the entries of a cache file, None when it is missing, old or not ours."""
    try:
        document = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # A cache that cannot be read is no failure: the list is fetched again.
        return None
    if not isinstance(document, dict):
        return None
    fetched_at, entries = document.get("fetched"), document.get("entries")
    if isinstance(fetched_at, bool) or not isinstance(fetched_at, (int, float)):
        return None
    if not 0 <= now - fetched_at < CACHE_S or not isinstance(entries, list):
        return None
    return entries if all(_is_entry(entry) for entry in entries) else None


def _is_entry(entry: Any) -> bool:
    return (
        isinstance(entry, dict)
        and set(entry) == {"value", "label"}
        and isinstance(entry["value"], str)
        and isinstance(entry["label"], str)
        and ENTRY_ID.fullmatch(entry["value"]) is not None
    )


def _write_cache(cache: Path, entries: list[dict[str, str]], now: float) -> None:
    """Write the cache file completely or not at all and clear away what has expired."""
    temporary = cache.with_name(f"{cache.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as file:
            json.dump({"fetched": int(now), "entries": entries}, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(cache)
        _remove_expired(cache.parent, now)
    except OSError as error:
        # The search works without the cache (it only fetches more often). Standard output
        # ends up in the log of the service.
        print(f"waste: list not cached in {cache.name}: {error}")
        temporary.unlink(missing_ok=True)


def _remove_expired(files_dir: Path, now: float) -> None:
    """Delete cache files nobody reads any more: other towns, and leftovers of a killed run."""
    for path in files_dir.iterdir():
        if path.name.startswith(CACHE_PREFIXES) and now - path.stat().st_mtime >= CACHE_S:
            path.unlink(missing_ok=True)
