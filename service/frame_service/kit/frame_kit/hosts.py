"""Host names against the entries of `network` in plugin.json, the one place that decides.

The starter of the data parts uses it for its guard and `frame_kit.net` for redirects, so
both read an entry the same way. Imports only `ipaddress`, which the starter needs anyway:
it loads this module for every call.

It also says which names and addresses lead to this machine itself (`is_loopback`): the one
definition for the kit, the starter, the broker and the requests of the service's core.

An entry is a name (`api.example.org`), all names below one (`*.example.org`) or all names
whose first part ends as given (`*-api.example.org`: one part, so nothing below such a name).

Only a host name in the strict sense fits an entry (`is_name`): a wildcard looks at the end of
what was asked for, and the resolver may read something else than that end says. It cuts a
name at a NUL byte: `16843009`, such a byte and `-api.example.org` would fit the entry
`*-api.example.org` and lead to the address 1.1.1.1.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable

BELOW, ENDING = "*.", "*-"
NAME_MAX, PART_MAX = 253, 63
NAME_CHARACTERS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")


def is_name(host: str) -> bool:
    """Tell whether a text is a host name: parts of a-z, 0-9 and `-`, with dots between them.

    Lower case and without a dot at its end, as everything here is compared. An IPv4 address
    has this shape as well. An IPv6 address, a name with other letters or with anything a
    resolver could read differently (NUL, spaces, a slash) does not.
    """
    if len(host) > NAME_MAX:
        return False
    return all(
        0 < len(part) <= PART_MAX and NAME_CHARACTERS.issuperset(part) for part in host.split(".")
    )


def matches(host: str, entry: str) -> bool:
    """Tell whether a host name (lower case, no dot at its end) fits one entry."""
    if entry.startswith(BELOW):
        return host.endswith(entry[1:])
    if entry.startswith(ENDING):
        first_part = host[: len(host) - len(entry) + 1]
        return host.endswith(entry[1:]) and bool(first_part) and "." not in first_part
    return host == entry


def host_matches(host: str, entries: Iterable[str]) -> bool:
    """Tell whether a host name fits one of the entries. What is no host name fits none."""
    return is_name(host) and any(matches(host, entry) for entry in entries)


def is_loopback(host: str) -> bool:
    """Tell whether a name or address means this machine itself.

    That is `localhost` and every loopback address (127.0.0.0/8, `::1`), also with a zone
    (`::1%lo`) and as an IPv4 address inside an IPv6 one (`::ffff:127.0.0.1`). Another name
    is never this machine here, whatever it leads to.
    """
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        return False  # a name, not an address
    inner = getattr(address, "ipv4_mapped", None)
    return bool((inner or address).is_loopback)
