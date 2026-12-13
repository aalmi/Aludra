"""The sources the user enters (setting `own_sources`): feeds at addresses of the user's choice.

The project neither chooses nor judges them: the user decides for the own household (decision
of the owner, 08.12.2026). They are read like the feeds of the catalog, with the same pause
between requests and the same limits, but always as text: of an own feed no picture address is
read at all.

The service has checked the address (https, a name of the internet, port 443) and lets the data
part reach its host and nothing else (`own_hosts`). Here it is only checked again in shape, as
everything the request brings.
"""

from __future__ import annotations

import hashlib
import unicodedata
from typing import Any
from urllib.parse import urlsplit

from . import catalog
from .catalog import LANGUAGES, NAME_LENGTH, Operator, Source

SETTING = "own_sources"
ADDRESS, NAME, LANGUAGE = "address", "name", "language"
PREFIX = "own-"
# Feeds of news are far smaller. An own feed may be a long one (a blog with whole articles).
LIMIT_BYTES = 1_000_000
ITEMS_MAX = 10
# Own feeds have no category of their own: they stand with the headlines.
CATEGORY = "headlines"
ADDRESS_MAX = 500
# Signs that break a line or stand for none: they become a blank.
BLANKS = ("Cc", "Zl", "Zp")
# Signs that are not seen but steer the text (zero width, U+202E turns it round) or are no
# letter at all: they are taken out.
HIDDEN = ("Cf", "Co", "Cs", "Cn")


def sources(settings: dict[str, Any]) -> list[Source]:
    """Return the own sources of the settings in the order of the user, each address once."""
    entries = settings.get(SETTING)
    found: dict[str, Source] = {}
    for entry in entries if isinstance(entries, list) else []:
        own = source(entry)
        if own is not None and own.address not in found:
            found[own.address] = own
    return list(found.values())


def clean(text: str) -> str:
    """Return a name as it may be shown: without hidden or steering signs, blanks collapsed."""
    kept = (
        " " if unicodedata.category(sign) in BLANKS else sign
        for sign in text
        if unicodedata.category(sign) not in HIDDEN
    )
    return " ".join("".join(kept).split())


def source(entry: object) -> Source | None:
    """Return the source of one entry, None if the entry is unusable."""
    if not isinstance(entry, dict):
        return None
    address, name, language = entry.get(ADDRESS), entry.get(NAME), entry.get(LANGUAGE)
    if not isinstance(address, str) or len(address) > ADDRESS_MAX:
        return None
    host = urlsplit(address).hostname if address.startswith("https://") else None
    if not host or language not in LANGUAGES:
        return None
    named = clean(name)[:NAME_LENGTH].strip() if isinstance(name, str) else ""
    named = named or host[:NAME_LENGTH]
    # The kept items carry the name and the language: another one of either reads anew.
    marked = "\n".join((address, named, str(language)))
    identifier = PREFIX + hashlib.sha256(marked.encode()).hexdigest()[:12]
    return Source(
        id=identifier,
        operator=_operator(identifier, named, host),
        site=host,
        reader="feed",
        address=address,
        language=str(language),
        countries=(),
        category=CATEGORY,
        max_items=ITEMS_MAX,
        limit_bytes=LIMIT_BYTES,
        max_chars=None,
        order=None,
        label=None,
        link_filter=None,
    )


def _operator(identifier: str, name: str, host: str) -> Operator:
    """Return who runs an own source: no terms and no pictures, under the name of the user.

    A host of an operator of the catalog counts as that operator: its requests go into the
    same hour as those of the catalog (`hourly_limit`).
    """
    listed = next((s.operator for s in catalog.sources() if host in s.operator.hosts), None)
    return Operator(
        id=listed.id if listed else identifier,
        name=name,
        legacy=False,
        pictures=False,
        hosts=(host,),
        hourly_limit=listed.hourly_limit if listed else None,
        attribution=None,
        terms={},
        note={},
    )
