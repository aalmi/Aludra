"""The check of an own source before it is stored: the address is fetched once, as a trial.

The service calls `check` for a new or changed entry of `own_sources` (docs/plugins.md). The
answer is the entry, with the name from the feed where the user left it empty, or the key of a
sentence in `messages` of plugin.json that says what is wrong.
"""

from __future__ import annotations

from typing import Any
from xml.etree import ElementTree

from frame_kit import net

from . import feeds, own, reading
from .catalog import NAME_LENGTH

# The surfaces wait 40 s for the check. Starting Python on the device takes a few of them.
TIMEOUT_S = 12
ATOM = feeds.ATOM
ROOTS = ("rss", ATOM + "feed")
# The keys of `messages` in plugin.json.
NOT_ALLOWED = "own_not_allowed"
TOO_LARGE = "own_too_large"
UNREACHABLE = "own_unreachable"
NO_FEED = "own_no_feed"
REDIRECTED = "own_redirected"


def check(request: dict[str, Any]) -> dict[str, Any]:
    """Return the checked entry of `own_sources`, or why it cannot be stored."""
    if request["key"] != own.SETTING:
        raise ValueError("this setting has no check")
    entry = dict(request["entry"])
    source = own.source({**entry, own.NAME: ""})
    if source is None:
        return {"refused": NO_FEED}
    try:
        document = net.get_bytes(
            reading.address(source), limit_bytes=own.LIMIT_BYTES, timeout_s=TIMEOUT_S
        )
    except net.FetchError as error:
        return {"refused": _reason(error)}
    try:
        root = feeds.parse(document)
    except (ValueError, ElementTree.ParseError):
        return {"refused": NO_FEED}
    if root.tag not in ROOTS or not feeds.items_of(root, pictures=False):
        return {"refused": NO_FEED}
    name = own.clean(str(entry.get(own.NAME) or ""))
    return {"entry": {**entry, own.NAME: name or _name(root, source.site)}}


def _reason(error: net.FetchError) -> str:
    """Return the key of the sentence for a request that failed."""
    if error.redirected:
        return REDIRECTED
    if error.denied:
        return NOT_ALLOWED
    if error.too_large:
        return TOO_LARGE
    if error.status is not None:
        return NO_FEED  # the server answered, but with an error: nothing to read there
    return UNREACHABLE


def _name(root: ElementTree.Element, host: str) -> str:
    """Return the title of the feed as the name of the source, its host where it has none."""
    channel = root.find("channel")
    raw = channel.findtext("title") if channel is not None else root.findtext(ATOM + "title")
    title = own.clean(feeds.plain_text(raw or ""))
    return title[:NAME_LENGTH].strip() or host[:NAME_LENGTH]
