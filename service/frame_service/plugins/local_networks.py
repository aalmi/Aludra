"""The networks this machine is in, as the kernel lists them (Linux): its own prefixes.

A name the user gives (an own feed) must not lead into the home network. Private and special
addresses are refused anyway (broker.py). With IPv6 the devices at home have addresses on the
internet as well, in the prefix the provider gave the household: on the list of the broker they
pass. The prefixes of the own interfaces close that gap: `/proc/net/if_inet6` names every
address with the length of its prefix, `/proc/net/route` the IPv4 networks reached without a
gateway. Where the files are missing (macOS, tests) there are none. A provider prefix that is
larger than the one of the interface (a /56 split into several /64) is only covered in its
part this machine is in.
"""

from __future__ import annotations

import ipaddress
import socket
import struct
from pathlib import Path
from typing import Union

from .. import journal

IF_INET6 = Path("/proc/net/if_inet6")
ROUTE = Path("/proc/net/route")
Network = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]


def local_networks(if_inet6: Path = IF_INET6, route: Path = ROUTE) -> tuple[Network, ...]:
    """Return the networks of the own interfaces. Unreadable lines are left out."""
    found: list[Network] = [*_ipv6(_lines(if_inet6)), *_ipv4(_lines(route)[1:])]
    return tuple(dict.fromkeys(found))


def _lines(path: Path) -> list[list[str]]:
    try:
        text = path.read_text(encoding="ascii", errors="replace")
    except OSError as error:
        # A missing file is the normal case where this is not Linux.
        journal.note(f"networks of this machine ({path})", error, missing_ok=True)
        return []
    return [line.split() for line in text.splitlines()]


def _ipv6(lines: list[list[str]]) -> list[Network]:
    """Lines of if_inet6: address (32 hex digits), index, prefix length (hex), scope ..."""
    return [network for parts in lines if (network := _ipv6_line(parts)) is not None]


def _ipv6_line(parts: list[str]) -> Network | None:
    try:
        address = ipaddress.IPv6Address(int(parts[0], 16))
        return ipaddress.IPv6Network((address, int(parts[2], 16)), strict=False)
    except (IndexError, ValueError):
        return None


def _ipv4(lines: list[list[str]]) -> list[Network]:
    """Lines of route: interface, destination, gateway, flags ... mask (hex, little endian)."""
    return [network for parts in lines if (network := _ipv4_line(parts)) is not None]


def _ipv4_line(parts: list[str]) -> Network | None:
    try:
        destination, gateway, mask = (_ipv4_of(parts[index]) for index in (1, 2, 7))
        if gateway != "0.0.0.0" or mask == "0.0.0.0":  # noqa: S104 - only what is reached directly
            return None
        return ipaddress.IPv4Network(f"{destination}/{mask}", strict=False)
    except (IndexError, ValueError, struct.error):
        return None


def _ipv4_of(hexadecimal: str) -> str:
    return socket.inet_ntoa(struct.pack("<I", int(hexadecimal, 16)))
