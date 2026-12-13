"""Reads one source of the catalog into items that name it: its operator, address and terms."""

from __future__ import annotations

import os
from collections.abc import Iterable

from . import feeds, items, tagesschau
from .catalog import Source

Item = items.Item
# Tests redirect the sources to stand-ins on this machine: the beginning of an address and the
# variable that replaces it. The longer of two beginnings comes first.
REDIRECTS = (
    ("https://www.tagesschau.de/api2u/homepage", "ALUDRA_TAGESSCHAU"),
    ("https://www.tagesschau.de/api2u/news/?ressort=wirtschaft", "ALUDRA_TAGESSCHAU_W"),
    ("https://www.tagesschau.de/api2u/news/?", "ALUDRA_TAGESSCHAU_N"),
    ("https://www.heise.de/rss/heise-top-atom.xml", "ALUDRA_RSS_TECH"),
    ("https://feeds.bbci.co.uk/arabic/rss.xml", "ALUDRA_RSS_BBC"),
    ("https://www.france24.com/ar/rss", "ALUDRA_RSS_F24"),
)


def address(source: Source) -> str:
    """Return the address to ask for a source, redirected where a test says so."""
    for beginning, variable in REDIRECTS:
        redirected = os.environ.get(variable)
        if redirected and source.address.startswith(beginning):
            return redirected + source.address[len(beginning) :]
    return source.address


def read(source: Source) -> list[Item]:
    """Return the items of a source, at most `max_items`, each labelled with its source.

    Raises what asking and reading raise (source.READ_ERRORS).
    """
    url = address(source)
    if source.reader == "tagesschau":
        found = tagesschau.read(url, source.order, source.limit_bytes)
    else:
        found = feeds.read(url, pictures=source.operator.pictures, limit_bytes=source.limit_bytes)
    kept = _distinct(item for item in found if _passes(item, source.link_filter))
    return [_labelled(item, source) for item in kept[: source.max_items]]


def _passes(item: Item, link_filter: str | None) -> bool:
    """Tell whether an item is kept: with a filter only one whose link holds it (`/it/`)."""
    return link_filter is None or link_filter in (item["url"] or "")


def _distinct(found: Iterable[Item]) -> list[Item]:
    """Return the items without a second one of the same headline (some feeds repeat them)."""
    seen: set[str] = set()
    distinct = []
    for item in found:
        if item["title"] not in seen:
            seen.add(item["title"])
            distinct.append(item)
    return distinct


def _labelled(item: Item, source: Source) -> Item:
    """Return the item with what the display needs to know of its source."""
    shortened = items.fit(item, source.max_chars) if source.max_chars else item
    return {
        **shortened,
        "feed": source.id,
        "source": source.operator.name,
        "site": source.site,
        "language": source.language,
        "attribution": source.operator.attribution,
        "text_only": not source.operator.pictures,
    }
