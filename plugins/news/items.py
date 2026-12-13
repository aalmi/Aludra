"""The one shape of a news item, and how its texts are cut to the limits.

A text that is cut ends in "…", so nobody takes the shortened text for the whole one (the
European Commission asks for changes to be marked, docs/data-sources.md).
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

from frame_kit import net

Item = dict[str, Any]
ELLIPSIS = "…"
# Addresses of articles are far shorter. Every item carries one in `data`, which the service
# refuses beyond 256 kB.
LINK_LENGTH_MAX = 500
# A blank or control character inside an address: the service takes no such link, and one
# refused link would fail the whole fetch.
ADDRESS_GAP = re.compile(r"[\s\x00-\x1f\x7f]")
# The most links the service takes (`links` of the result of `fetch`).
LINKS_MAX = 50
# Less room than this after the headline leaves the item without text.
TEXT_MIN = 20


def cut(text: str, length: int) -> str:
    """Return the text, cut to `length` characters with "…" at the end if it is longer."""
    if len(text) <= length:
        return text
    return text[: length - len(ELLIPSIS)].rstrip() + ELLIPSIS


def make(  # noqa: PLR0913 - one call describes one item completely
    title: str,
    text: str | None,
    *,
    topline: str | None = None,
    credit: str | None = None,
    breaking: bool = False,
    pictures: tuple[str | None, str | None] = (None, None),
    url: str | None = None,
    published: int | None = None,
) -> Item:
    """Return an item as a reader delivers it. The source and its labels follow later."""
    return {
        "title": title,
        "topline": topline,
        "text": text,
        "credit": credit,
        "breaking": breaking,
        "url": url,
        "published": published,
        "image": None,
        "image_large": None,
        "image_aspect": None,
        "image_large_aspect": None,
        "image_url": pictures[0],
        "image_large_url": pictures[1],
    }


def fit(item: Item, max_chars: int) -> Item:
    """Cut headline and text together to `max_chars` characters (a condition of some terms)."""
    title = cut(item["title"], max_chars)
    room = max_chars - len(title)
    text = item["text"]
    shortened = cut(text, room) if text and room >= TEXT_MIN else None
    return {**item, "title": title, "text": shortened}


def link(value: object) -> str | None:
    """Return the address of an article if it may be kept: https only, not overly long.

    A fragment is left out: it only marks where the reader came from (a feed may add `#ref=rss`).
    In test mode (`ALUDRA_TEST`) the stand-ins for the sources serve over http on this machine.
    """
    if not isinstance(value, str):
        return None
    address = value.strip().split("#", 1)[0]
    if len(address) > LINK_LENGTH_MAX:
        return None
    is_test = bool(os.environ.get("ALUDRA_TEST")) and net.is_loopback_http(address)
    return address if address.startswith("https://") or is_test else None


def moment(text: object, *, iso: bool) -> int | None:
    """Return the moment a feed names in Unix seconds, None if it names none that can be read.

    `iso`: written as in Atom and the interface of tagesschau.de (`2026-06-24T09:01:33+02:00`),
    otherwise as in RSS (`Sun, 29 Nov 2026 21:41:00 +0100`). A moment without zone counts as UTC.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        written = text.strip()
        # Python before 3.11 does not read the "Z" of UTC.
        found = (
            datetime.fromisoformat(written.replace("Z", "+00:00"))
            if iso
            else parsedate_to_datetime(written)
        )
        zoned = found if found.tzinfo else found.replace(tzinfo=timezone.utc)
        seconds = int(zoned.timestamp())
    # What a feed may hold instead of a date, also one beyond what the clock counts.
    except (ValueError, TypeError, IndexError, OverflowError, OSError):
        return None
    # Before 1970 no feed has published: such a date is a fault, and Unix seconds start there.
    return seconds if seconds >= 0 else None


def _linkable(url: object) -> bool:
    """Tell whether the service takes this address as a link: https, no blank, not too long."""
    if not isinstance(url, str):
        return False
    tidy = not ADDRESS_GAP.search(url) and len(url) <= LINK_LENGTH_MAX
    return tidy and url.startswith("https://")


def links(shown: list[Item], max_age_s: int) -> list[Item]:
    """Return links to the items the frame shows, for a surface that can open them (phone page).

    Only items with an https address: in test mode the stand-ins of the sources serve plain
    http on this machine, which the service does not take as a link. `until` is when the
    display drops the item by itself, `max_age_s` after its source delivered it.
    """
    found = [item for item in shown if _linkable(item.get("url"))]
    return [
        {
            "title": item["title"],
            "source": item["source"],
            "url": item["url"],
            "language": item.get("language"),
            "time": item.get("published"),
            "until": item["fetched"] + max_age_s if isinstance(item.get("fetched"), int) else None,
        }
        for item in found[:LINKS_MAX]
    ]
