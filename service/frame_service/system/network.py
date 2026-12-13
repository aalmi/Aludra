"""Whether the device has a way into the network.

Right after switching on, the Wi-Fi is not connected yet. Whoever needs the network asks
here first and waits, instead of failing and reporting an error that is none. `watch`
tells when the way appears. "A way" is a default route in the tables of the kernel: an
address alone is not enough, the cable to a computer gives one without leading anywhere.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

from .. import journal

ROUTES_V4 = Path("/proc/net/route")
ROUTES_V6 = Path("/proc/net/ipv6_route")
WATCH_INTERVAL_S = 2.0
# /proc/net/route: interface, destination, gateway, flags, ..., mask (8th). All hexadecimal.
V4_DESTINATION, V4_FLAGS, V4_MASK, V4_FIELDS = 1, 3, 7, 8
ROUTE_UP = 0x1
# /proc/net/ipv6_route: destination, its prefix length, ..., interface (last).
V6_FIELDS = 10
V6_ANYWHERE = "0" * 32
LOOPBACK = "lo"


def _lines(table: Path) -> list[list[str]] | None:
    """Return the entries of a routing table as fields. None if it cannot be read."""
    try:
        text = table.read_text(encoding="ascii", errors="replace")
    except OSError:
        return None  # not Linux, or (IPv6) switched off: this table says nothing
    return [line.split() for line in text.splitlines()]


def _leads_out_v4(fields: list[str]) -> bool:
    if len(fields) < V4_FIELDS or fields[V4_DESTINATION] != "00000000":
        return False
    try:
        return fields[V4_MASK] == "00000000" and bool(int(fields[V4_FLAGS], 16) & ROUTE_UP)
    except ValueError:
        return False  # the heading of the table


def _leads_out_v6(fields: list[str]) -> bool:
    # the kernel always lists a default route on "lo" that rejects everything
    anywhere = len(fields) >= V6_FIELDS and fields[0] == V6_ANYWHERE and fields[1] == "00"
    return anywhere and fields[-1] != LOOPBACK


class Network:
    """Tells whether there is a way into the network, and when one appears."""

    def __init__(
        self, test: bool, routes_v4: Path = ROUTES_V4, routes_v6: Path = ROUTES_V6
    ) -> None:
        """Create the view on the routing tables. In test mode the network counts as there."""
        self._test = test
        self._routes_v4 = routes_v4
        self._routes_v6 = routes_v6
        self.on_online: Callable[[], None] = lambda: None

    def online(self) -> bool:
        """Tell whether a default route exists (IPv4 or IPv6).

        Only a known absence counts as offline: where no table can be read, and in test
        mode (the sources are on this machine then), the answer is yes.
        """
        if self._test:
            return True
        v4, v6 = _lines(self._routes_v4), _lines(self._routes_v6)
        if v4 is None and v6 is None:
            return True
        return any(map(_leads_out_v4, v4 or [])) or any(map(_leads_out_v6, v6 or []))

    def watch(self) -> None:
        """Call `on_online()` whenever the way into the network appears, forever (background work).

        Also once at the start if it is there already, so that nobody who looked a moment
        before waits in vain. Returns at once in test mode.
        """
        if self._test:
            return
        online = False
        while True:
            now = self.online()
            if now != online:
                journal.log("network: connected" if now else "network: no connection")
                online = now
                if online:
                    self.on_online()
            time.sleep(WATCH_INTERVAL_S)
