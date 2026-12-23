"""Addresses the user gives a plugin to fetch (a field of type `url`): https, a name, the internet.

The host of every such address becomes reachable for the data part of that plugin, on port 443
only (`own_hosts`, broker.py). So the core checks the address, not the plugin, and refuses what
is no name on the internet already here: an address in any notation (`127.1`, `2130706433`,
`0x7f.0.0.1`, `[::1]`, digits of other scripts that IDNA turns into these), a user part
(`example.org@10.0.0.1`), a port other than 443 and the names that never leave the home network
(`localhost`, `.local`, `.home.arpa` ...).

What a name leads to is not decided here. The broker resolves it at every connection, refuses
what is not on the internet and connects to the very address it checked (no second lookup that
could answer differently). A name that is fine here may still lead into the home network.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from frame_kit.hosts import is_name

ADDRESS_MAX = 500
HTTPS_PORT = 443
# An address that names no scheme is taken as https: "example.org/feed".
SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
# How calendars are handed out to be subscribed to: the same address, fetched over https.
WEBCAL = re.compile(r"webcals?://", re.IGNORECASE)
# The last part of a name on the internet is letters, or the ASCII form of letters of another
# script. Digits there would make an address of the name (`127.1`, `1.2.3.0x4`).
TOP_LABEL = re.compile(r"[a-z]{2,63}|xn--[a-z0-9-]{1,59}")
# A part of a name neither begins nor ends with a hyphen (RFC 1123).
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
# Names that lead into the home network or nowhere (RFC 6761, 6762, 8375, 7686 and the suffixes
# routers hand out). Not `.test` and `.example`: they lead nowhere on the internet either, and
# the broker refuses whatever they lead to in the home network.
LOCAL_NAMES = (
    "localhost", "localdomain", "local", "internal", "lan", "home", "corp", "intranet", "private",
    "arpa", "onion", "invalid", "fritz.box",
)  # fmt: skip
# What may stay as it is in the path and the query (RFC 3986). Everything else is %-encoded,
# letters of other scripts as UTF-8.
PATH_SAFE = "/%:@!$&'()*+,;=~-._"
QUERY_SAFE = PATH_SAFE + "?"
# Why an address is refused, as the API names it (`address_not_https`, `address_not_allowed`).
NOT_HTTPS = "not_https"
NOT_ALLOWED = "not_allowed"
UNUSABLE = "unusable"
# The same address twice in one list (`address_duplicate`): it would be fetched twice.
DUPLICATE = "duplicate"


class AddressError(ValueError):
    """An address is refused. `reason` is NOT_HTTPS, NOT_ALLOWED or UNUSABLE."""

    def __init__(self, reason: str) -> None:
        """Remember why."""
        super().__init__(reason)
        self.reason = reason


def checked(value: Any) -> str:
    """Return the address in the one form it is stored and fetched in. Raises AddressError."""
    if not isinstance(value, str):
        raise AddressError(UNUSABLE)
    text = value.strip()
    if not text or len(text) > ADDRESS_MAX or not text.isprintable():
        raise AddressError(UNUSABLE)
    if any(character.isspace() for character in text) or "\\" in text:
        raise AddressError(NOT_ALLOWED)  # read differently by different programs
    text = WEBCAL.sub("https://", text, count=1) if WEBCAL.match(text) else text
    if not SCHEME.match(text):
        text = "https://" + text
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:  # a port that is no number, a broken [address]
        raise AddressError(NOT_ALLOWED) from None
    if parts.scheme.lower() != "https":
        raise AddressError(NOT_HTTPS)
    if "@" in parts.netloc or port not in (None, HTTPS_PORT):
        raise AddressError(NOT_ALLOWED)
    host = internet_name(parts.hostname or "")
    path = quote(parts.path or "/", safe=PATH_SAFE)
    address = urlunsplit(("https", host, path, quote(parts.query, safe=QUERY_SAFE), ""))
    if len(address) > ADDRESS_MAX:  # longer than typed: the scheme, letters written as %C3%A4
        raise AddressError(UNUSABLE)
    return address


def internet_name(host: str) -> str:
    """Return a host name in ASCII and lower case if it may be a name on the internet."""
    try:
        name = host.removesuffix(".").encode("idna").decode("ascii").lower()
    except UnicodeError:  # an empty part, one longer than 63, letters IDNA does not take
        raise AddressError(NOT_ALLOWED) from None
    if not is_name(name) or not all(LABEL.fullmatch(part) for part in name.split(".")):
        raise AddressError(NOT_ALLOWED)
    if "." not in name:
        raise AddressError(NOT_ALLOWED)
    if not TOP_LABEL.fullmatch(name.rsplit(".", 1)[1]):
        raise AddressError(NOT_ALLOWED)
    if any(name == local or name.endswith("." + local) for local in LOCAL_NAMES):
        raise AddressError(NOT_ALLOWED)
    return name


def host_of(address: str) -> str:
    """Return the host of an address in the form `checked` gives."""
    return urlsplit(address).hostname or ""


def hosts_of(addresses: Iterable[Any]) -> tuple[str, ...]:
    """Return the hosts of addresses that pass `checked`, each once, in their order."""
    found: list[str] = []
    for address in addresses:
        try:
            host = host_of(checked(address))
        except AddressError:
            continue  # stored under an older rule or never valid: it opens nothing
        if host not in found:
            found.append(host)
    return tuple(found)
