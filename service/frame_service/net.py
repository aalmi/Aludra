"""Requests of the core to sources in the network (place names, place search).

Everything from outside is unreliable: every request has a time limit as a whole (looking up
the name, connecting, the head and the body together, as in the kit) and a size limit, and a
redirect is never followed: the service runs as root in the home network, and a source (or
the freely chosen service for place names) must not send it to another address there.
Plugins do not use this module. Their data parts run in processes of their own.
"""

from __future__ import annotations

import http.client
import json
import urllib.request
from typing import Any

from frame_kit import net as kit_net
from frame_kit import timed

# What fetching and reading foreign data is expected to raise (no network, cut-off or
# differently shaped answer).
FETCH_ERRORS = (
    OSError,
    ValueError,
    RecursionError,  # JSON nested deeper than Python goes
    KeyError,
    IndexError,
    TypeError,
    AttributeError,
    http.client.HTTPException,
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses every redirect. The answer 3xx then fails as an HTTPError."""

    def redirect_request(self, *_: Any, **__: Any) -> None:
        """Follow nothing."""
        return


def get_json(url: str, limit_bytes: int = 200_000, timeout_s: float = 15) -> Any:
    """Fetch an address and return its JSON content. Raises one of FETCH_ERRORS on failure.

    The time limit holds for the whole request (TimeoutError after it): a source that sends
    a byte now and then would otherwise hold the thread of a request for many minutes.
    """
    if not kit_net.is_requestable(url):  # https, or http on this machine (tests)
        raise ValueError(f"refused address {url[:80]}")
    # The time limit of the kit (`frame_kit/timed.py`, shipped with the core), with the rule
    # for redirects of the core: one way of keeping it, not two.
    try:
        data, _ = timed.fetch(url, {}, _NoRedirect(), limit_bytes=limit_bytes, timeout_s=timeout_s)
    except timed.Late:
        raise TimeoutError(f"no answer within {timeout_s:g} s") from None
    return json.loads(data)
