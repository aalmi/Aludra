"""Requests of data parts: encrypted, with a time limit, a size limit and no stray redirect.

    from frame_kit import net

    forecast = net.get_json("https://api.example.org/forecast?lat=52.5")

Every failure is a `FetchError`. Its text never holds the address: addresses of sources
carry access keys, and what a data part raises ends up in the journal of the service.

Every request names the frame honestly (`identity.user_agent()`, a data part cannot change
that) and accepts a packed answer (gzip), which is unpacked here.

What `get_bytes` and `get_json` take besides the address, by name:

- `limit_bytes`: the largest answer accepted. It holds for the bytes that are transferred
  and, if the source packed the answer, also for the unpacked ones.
- `timeout_s`: the time limit of the whole request: looking up the name, connecting, the head
  of the answer, every redirect and the body together (`timed`). An answer that trickles
  in fails in time (`offline` false) instead of taking the whole run, so a data part can
  count on a request ending after `timeout_s` at the latest.
- `redirect_hosts`: a redirect is followed within the host that was asked and to these
  (entries as in `network` of plugin.json, where they have to be named as well).
- `headers`: request headers of the data part's own, for example `Accept`, `Authorization`
  or `If-None-Match`. At most 8. Names of letters, digits and hyphens (up to 40), values
  of printable ASCII (up to 200). Not possible are `User-Agent`, `Host`, `Accept-Encoding`,
  `Connection`, `Content-Length`, `Transfer-Encoding`, `Cookie` and everything beginning
  with `Proxy-`. A redirect to another host, port or scheme does not get them. The answer
  304 ("not changed") to `If-None-Match` or `If-Modified-Since` arrives as a `FetchError`
  with `status == 304`. The kit hands back no headers of the answer, so an `ETag` cannot be
  read. `If-Modified-Since` with the time of the last answer works.

A request the service does not let through (a host that is not named, a name that leads into
the home network, a port other than 443 for a host the user named) and a redirect that is not
followed fail as a `FetchError` with `denied`.
"""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
import zlib
from collections.abc import Collection, Mapping
from typing import IO, Any
from urllib.parse import urlsplit

from . import hosts, timed

TIMEOUT_S = 15.0
LIMIT_BYTES = 200_000
# The usual ways of writing this machine. Kept for data parts that read it. What counts as
# this machine is decided by `hosts.is_loopback` (any loopback address).
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
MAX_HEADERS = 8
HEADER_NAME = re.compile(r"[A-Za-z0-9-]{1,40}")
HEADER_VALUE = re.compile(r"[\x20-\x7e]{0,200}")
# Request headers a data part cannot give: the kit sets them itself, or they would change
# who asks, whom, and how the answer is framed.
REFUSED_HEADERS = frozenset(
    {
        "user-agent",
        "host",
        "accept-encoding",
        "connection",
        "content-length",
        "transfer-encoding",
        "cookie",
    }
)
REFUSED_HEADER_PREFIX = "proxy-"
GZIP_ENCODINGS = frozenset({"gzip", "x-gzip"})
GZIP_WINDOW_BITS = 31  # zlib: a gzip stream with its header and checksum


class FetchError(Exception):
    """A source gave no usable answer.

    `status` is the HTTP status if the source answered with an error. `offline` says that no
    answer arrived at all (no network, name unknown, time limit), so asking again soon is
    worthwhile. `too_large` says that the answer is longer than `limit_bytes`: asking again
    with the same limit brings the same. `denied` says that the address may not be asked at
    all (the service refused the connection, or a redirect led elsewhere). `redirected` tells
    the second case apart: the source answered, but points to another host or away from https.
    """

    def __init__(self, message: str, status: int | None = None, offline: bool = False) -> None:
        """Keep what the caller needs to choose its reaction."""
        super().__init__(message)
        self.status = status
        self.offline = offline
        self.too_large = False
        self.denied = False
        self.redirected = False


class RedirectRefused(ValueError):  # noqa: N818 - not a fault of the kit: the source points away
    """A redirect leads to a host that was not named, or away from the encryption."""


def host_of(url: str) -> str:
    """Return the host name of an address in lower case, or "" if it has none."""
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:  # urlsplit refuses malformed addresses such as "https://[::1"
        return ""


# Whether a host is among entries as `network` of plugin.json lists them (see `hosts`).
host_matches = hosts.host_matches
# Whether a name or address means this machine itself (see `hosts`).
is_loopback = hosts.is_loopback


def is_loopback_http(url: str) -> bool:
    """Tell whether an address is plain http on this machine (the stand-ins of tests)."""
    return url.startswith("http://") and is_loopback(host_of(url))


def is_requestable(url: str) -> bool:
    """Tell whether an address may be requested: https, or http on this machine (tests)."""
    return url.startswith("https://") or is_loopback_http(url)


class _ListedRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only within the host that was asked or to a host named beforehand."""

    def __init__(self, hosts: Collection[str], own_headers: Collection[str] = ()) -> None:
        self._hosts = hosts
        self._own_headers = own_headers

    def redirect_request(  # noqa: PLR0913, PLR0917 - signature set by the base class
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        """Refuse a redirect that leaves the named hosts or the encryption."""
        # Otherwise a listed host could send the plugin to any address, also in the home network.
        target, asked = host_of(newurl), host_of(req.full_url)
        if not is_requestable(newurl) or not (target == asked or host_matches(target, self._hosts)):
            fp.close()  # the refused answer would keep its connection open
            raise RedirectRefused("redirect to another host refused")
        followed = super().redirect_request(req, fp, code, msg, headers, newurl)
        if followed is not None and urlsplit(newurl)[:2] != urlsplit(req.full_url)[:2]:
            # What the data part added (a key, the mark of its copy) was meant for the server it
            # asked (scheme, host and port), not for the one it points to: another port of the
            # same host may be another program. Spelled differently counts as another, too.
            for name in self._own_headers:
                followed.remove_header(name.capitalize())
        return followed


def _checked_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    """Return the request headers a data part gave. Raise `FetchError` if one is not allowed."""
    try:
        own = dict(headers or {})
        well_formed = all(
            HEADER_NAME.fullmatch(name) and HEADER_VALUE.fullmatch(value)
            for name, value in own.items()
        )
    except (TypeError, ValueError):  # no mapping, or a name or value that is no text
        well_formed = False
    if not well_formed or len(own) > MAX_HEADERS:
        raise FetchError("the request headers are malformed or too many")
    for name in own:
        lower = name.lower()
        if lower in REFUSED_HEADERS or lower.startswith(REFUSED_HEADER_PREFIX):
            raise FetchError(f"the request header {name} cannot be set by a data part")
    return own


def _unpacked(data: bytes, encoding: str, limit_bytes: int) -> bytes:
    """Return the body of an answer, unpacked if the source packed it. Never beyond the limit."""
    if not encoding or encoding == "identity":
        return data
    if encoding not in GZIP_ENCODINGS:
        raise ValueError("answer packed in a way that was not asked for")
    unpacker = zlib.decompressobj(wbits=GZIP_WINDOW_BITS)
    try:
        # The limit is given to zlib: a few kilobytes that unpack to gigabytes stop here.
        body = unpacker.decompress(data, limit_bytes + 1)
    except zlib.error:
        raise ValueError("packed answer is broken") from None
    if len(body) > limit_bytes:
        raise timed.TooLarge("answer larger than the limit")
    if not unpacker.eof:
        raise ValueError("packed answer is cut off")
    return body


def _download(
    url: str,
    limit_bytes: int,
    timeout_s: float,
    hosts: Collection[str],
    headers: Mapping[str, str],
) -> bytes:
    """Return the answer to a GET request. The errors of urllib pass through unchanged.

    What fails because the time ran out is `timed.Late`.
    """
    sent = {**headers, "Accept-Encoding": "gzip"}
    redirects = _ListedRedirects(hosts, list(headers))
    data, encoding = timed.fetch(url, sent, redirects, limit_bytes=limit_bytes, timeout_s=timeout_s)
    return _unpacked(data, encoding, limit_bytes)


def get_bytes(
    url: str,
    *,
    limit_bytes: int = LIMIT_BYTES,
    timeout_s: float = TIMEOUT_S,
    redirect_hosts: Collection[str] = (),
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """Return the answer to a GET request. The options are described at the top of the module.

    Raises:
        FetchError: The address is not https or a header is not allowed (nothing is sent
            then), the source cannot be reached or answers with an error (also 304), the
            answer is longer than `limit_bytes` or broken, or a redirect leads elsewhere.
    """
    # The errors of urllib know the address and with it an access key. They end here: what is
    # raised instead says only what the caller needs, and `from None` keeps the original out
    # of the traceback that the service writes to its journal.
    if not is_requestable(url):
        raise FetchError("address is neither https nor on this machine")
    own_headers = _checked_headers(headers)
    try:
        return _download(url, limit_bytes, timeout_s, redirect_hosts, own_headers)
    except timed.Late:
        raise FetchError(f"the source took longer than {timeout_s:g} s") from None
    except urllib.error.HTTPError as error:
        error.close()
        raise FetchError("the source answered with an error", status=error.code) from None
    except (RedirectRefused, PermissionError) as error:
        raise _denied(error) from None
    except OSError as error:
        reason = getattr(error, "reason", None)  # urllib wraps a refusal of the guard (URLError)
        if isinstance(reason, PermissionError):
            raise _denied(reason) from None
        raise FetchError("the source could not be reached", offline=True) from None
    except timed.TooLarge:
        raise _too_large() from None
    except (ValueError, http.client.HTTPException):
        raise FetchError("the answer of the source is unusable") from None


def _too_large() -> FetchError:
    """Return the error for an answer longer than its limit."""
    too_large = FetchError("the answer of the source is larger than the limit")
    too_large.too_large = True
    return too_large


def _denied(error: Exception) -> FetchError:
    """Return the error for a request that may not be made: never with the address in it."""
    refused = FetchError(
        "a redirect leads elsewhere"
        if isinstance(error, RedirectRefused)
        else "the service does not let this address through"
    )
    refused.denied = True
    refused.redirected = isinstance(error, RedirectRefused)
    return refused


def get_json(
    url: str,
    *,
    limit_bytes: int = LIMIT_BYTES,
    timeout_s: float = TIMEOUT_S,
    redirect_hosts: Collection[str] = (),
    headers: Mapping[str, str] | None = None,
) -> Any:
    """Return the JSON answer to a GET request. Options and `FetchError` as for `get_bytes`."""
    body = get_bytes(
        url,
        limit_bytes=limit_bytes,
        timeout_s=timeout_s,
        redirect_hosts=redirect_hosts,
        headers=headers,
    )
    try:
        return json.loads(body)
    except (ValueError, RecursionError):  # RecursionError: nested deeper than Python goes
        raise FetchError("the answer of the source is not JSON") from None
