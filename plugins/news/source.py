"""Data part of the plugin `news`: headlines of the sources the user chose.

The sources come from the catalog (`sources.json`, catalog.py). No source is chosen until the
user does, and each one is offered with a word on its terms. Only sources whose terms allow
their pictures, and the old sources of before the catalog, bring pictures. The others are shown
as text. Every item names its source. Besides them the user may enter up to five feeds of
their own (own.py), always read as text. Their check before storing is in checking.py.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from . import catalog, own, pictures
from .budget import file_name
from .catalog import Source
from .checking import check
from .items import links
from .state import MAX_AGE_S, READ_ERRORS, budgets, next_s, previous_state, refresh
from .suggestions import search

__all__ = ["READ_ERRORS", "check", "fetch", "search"]

CATEGORIES = catalog.CATEGORIES
# Nothing chosen, as a key of `messages` in plugin.json: the service shows the sentence in the
# language of the frame.
SETUP_SOURCES = "sources"
# The service refuses `data` beyond 256 kB. The lists are cut below that, with room for the
# names of the stored pictures, which are set after the cut.
DATA_LIMIT_BYTES = 230_000
ITEM_ROOM_BYTES = 120

Item = dict[str, Any]


class NewsError(Exception):
    """No source has ever delivered news, so there is nothing to show."""


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the news of all categories. Only sources that are due are asked."""
    started = time.monotonic()
    settings = request["settings"]
    chosen = chosen_sources(settings)
    if not chosen:
        return {"setup": SETUP_SOURCES}
    previous = request.get("previous")
    files_dir = Path(request["files_dir"])
    now = int(time.time())
    known = previous_state(previous, chosen, now)
    hours = budgets(chosen, files_dir, now)
    refresh(known, chosen, started, hours)
    # Without earlier data the run failed. With it, the items may have grown too old: then the
    # service must not keep showing them as the last good state, so empty lists go back.
    if not any(known.items.values()) and not isinstance(previous, dict):
        raise NewsError("no source delivered any news") from known.error
    for source_id, items in known.items.items():
        for item in items:  # the display drops an item two hours after this time by itself
            item["fetched"] = known.fetched[source_id]
    categories = fitted({key: _category(known.items, chosen, key) for key in CATEGORIES})
    offered = [key for key in CATEGORIES if any(source.category == key for source in chosen)]
    shown = categories[settings["category"] if settings["category"] in offered else offered[0]]
    others = [item for items in categories.values() for item in items if not _holds(shown, item)]
    pictures_missing = pictures.sync(
        [item for item in shown if item["image_url"]],
        [item for item in others if item["image_url"]],
        files_dir,
        started,
        _notes(),
    )
    data = {"categories": categories, "offered": offered, "fetched": known.fetched}
    result: dict[str, Any] = {"data": data, "next_s": next_s(known, hours)}
    result["links"] = links(shown, MAX_AGE_S)
    if known.failed or pictures_missing:
        result["incomplete"] = True
    return result


def chosen_sources(settings: dict[str, Any]) -> list[Source]:
    """Return the sources the user chose that the catalog still has, in its order, then the own."""
    chosen = settings.get("sources")
    entries = chosen if isinstance(chosen, list) else []
    wanted = {entry.get("value") for entry in entries if isinstance(entry, dict)}
    listed = [source for source in catalog.sources() if source.id in wanted]
    return listed + own.sources(settings)


def interleave(*lists: list[Item]) -> list[Item]:
    """Return the items of several lists in turn (first of A, first of B, second of A, ...)."""
    longest = max((len(items) for items in lists), default=0)
    return [items[index] for index in range(longest) for items in lists if index < len(items)]


def _category(items: dict[str, list[Item]], chosen: list[Source], category: str) -> list[Item]:
    """Return the items of one category: its chosen sources in turn, in the catalog order."""
    return interleave(*(items[source.id] for source in chosen if source.category == category))


def fitted(categories: dict[str, list[Item]]) -> dict[str, list[Item]]:
    """Return the lists cut from their ends until `data` stays below the limit of the service.

    The longest list loses its last item first, so every category keeps some.
    """
    lists = {key: list(items) for key, items in categories.items()}
    total = sum(_size(item) for items in lists.values() for item in items)
    while total > DATA_LIMIT_BYTES:
        longest = max(lists, key=lambda key: len(lists[key]))
        total -= _size(lists[longest].pop())
    return lists


def _size(item: Item) -> int:
    """Return the bytes an item takes in `data`, as the service counts them."""
    return len(json.dumps(item, ensure_ascii=False).encode()) + ITEM_ROOM_BYTES


def _holds(items: list[Item], wanted: Item) -> bool:
    """Tell whether the list holds this very item (not just an equal one)."""
    return any(item is wanted for item in items)


def _notes() -> tuple[str, ...]:
    """Return the files of the hours of requests, kept among the pictures in `files_dir`."""
    limited = {source.operator.id for source in catalog.sources() if source.operator.hourly_limit}
    return tuple(file_name(operator) for operator in sorted(limited))
