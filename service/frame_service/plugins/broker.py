"""The connection broker: the only way of a data part into the network.

On the device a data part runs in a network namespace without network (`frame_runner`).
When it connects, its guard sends the host it wants here. The broker checks the name against
`network` in plugin.json, resolves it in the service, refuses addresses that are not on the
internet (this machine, the home network: a declared name must not lead to the router or to
the API of the frame) and connects. The data part never learns a way of its own, and never
one to a host it did not declare.

The connected socket stays here. What the data part gets is one end of a pair of Unix
sockets, and the relay of the run carries the bytes (`relay.py`, which also says why: a TCP
socket in the hands of a data part can be connected again, to anything the service reaches).

Hosts the user named in the settings of the plugin (the host of an own feed, `own_hosts`)
are allowed besides: each exactly as named, never as a pattern, and only on port 443. They pass
the same check of the addresses: a name the user gave cannot lead into the home network either.
For them the prefixes of the own interfaces are refused as well: with IPv6 the devices at home
have addresses on the internet (`local_networks.py`).
The broker resolves the name itself and connects to the very address it checked, so a name
whose answer changes between two lookups (DNS rebinding) gains nothing.

The broker keeps its own copy of every end it handed over until the run ends (`close`,
called by the executor). A socket that exists only inside a message on its way is not safe:
macOS empties such a socket now and then, when the system collects descriptors in flight
(seen as an answer that the source sent and the data part never got, under load). With the
copy kept, the socket is always open somewhere while it travels. At the end of the run the
connections to the sources are closed as well: none outlasts the data part.
"""

from __future__ import annotations

import concurrent.futures
import ipaddress
import socket
import time
from typing import Any

from frame_kit.hosts import host_matches, is_name
from frame_runner import wire
from frame_runner.guard import TCP, is_loopback

from .local_networks import Network, local_networks
from .relay import Relay

MAX_CONNECTIONS = 64  # per run, a data part that opens more is broken
MAX_TIMEOUT_S = 15.0
MAX_HOST_LENGTH = 253
PORTS = range(1, 65536)
OWN_PORT = 443  # the one port of a host the user named: https
# What counts as the internet is decided by the lists below, not by `is_global`: its table
# changes between Python releases. 3.9.6 of macOS counts 6to4 (2002::/16) and the local NAT64
# prefix (64:ff9b:1::/48) as global and ::ffff:8.8.8.8 not, 3.13 the other way round. The lists
# follow the IANA special-purpose address registries for IPv4 and IPv6, and like them they age:
# a block the IANA adds there has to be added here. They refuse whole blocks also where the
# registry lets single entries through (192.0.0.9, 2001:1::1 and others), no data lives there.
# IPv4: this network, private, shared (RFC 6598), loopback, link-local, protocol assignments,
# documentation, the old 6to4 relays (RFC 7526), benchmarking (RFC 2544), multicast, reserved.
REFUSED_IPV4 = tuple(
    ipaddress.IPv4Network(net)
    for net in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
        "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16",
        "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4",
    )
)  # fmt: skip
# IPv6 on the internet is Global Unicast (RFC 4291) only. Everything outside it is refused by
# itself: loopback, IPv4 compatible, multicast, unique local, link-local and site-local. Only
# the IPv4 carrying blocks below are judged by the address they carry.
GLOBAL_UNICAST = ipaddress.IPv6Network("2000::/3")
# Within it: the protocol assignments with Teredo (RFC 2928, 4380), documentation (RFC 3849,
# RFC 9637) and 6to4 (RFC 3056, deprecated by RFC 7526), whatever IPv4 address they carry.
REFUSED_IPV6 = tuple(
    ipaddress.IPv6Network(net) for net in ("2001::/23", "2001:db8::/32", "2002::/16", "3fff::/20")
)
# IPv4 mapped (RFC 4291) and NAT64 with the well-known prefix (RFC 6052): they lead to the IPv4
# address in their last 32 bits and are judged by it. The local NAT64 prefix 64:ff9b:1::/48
# (RFC 8215) lies outside Global Unicast and is refused.
CARRYING_IPV4 = (ipaddress.IPv6Network("64:ff9b::/96"), ipaddress.IPv6Network("::ffff:0:0/96"))
# Refused hosts that are remembered per run, for the journal: a data part can ask for as many
# different names as it likes, and each one would otherwise be kept and compared.
DENIED_MAX = 20
# Name lookups run here, so that a lookup can be given up when its time is over: getaddrinfo
# itself has no time limit. A lookup given up goes on until the resolver gives up as well.
# While all of these hang, further lookups wait for one of them and run out of time too.
LOOKUPS = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="lookup")


class Broker:
    """Answers the connection requests of one run of one data part."""

    def __init__(
        self,
        hosts: tuple[str, ...],
        loopback: bool,
        deadline: float,
        own_hosts: tuple[str, ...] = (),
    ) -> None:
        """Create the broker. `loopback` (test mode) also allows this machine.

        `deadline` (by `time.monotonic`) is the end of the run: no connection outlasts it.
        `own_hosts`: names the user gave, reachable on port 443 only.
        """
        self._hosts = [host.lower().rstrip(".") for host in hosts]
        self._own = frozenset(own_hosts)
        self._home: tuple[Network, ...] = local_networks() if own_hosts else ()
        self._loopback = loopback
        self._deadline = deadline
        self._count = 0
        self._handed: list[socket.socket] = []
        self._relay: Relay | None = None  # made for the first connection
        self.denied: list[str] = []

    def __enter__(self) -> Broker:
        """Answer requests inside a `with` block. Every connection is closed at its end."""
        return self

    def __exit__(self, *_exception: object) -> None:
        """Close the connections of the run (`close`)."""
        self.close()

    def close(self) -> None:
        """Close the broker's copies of the ends it handed over and the connections behind them."""
        for end in self._handed:
            end.close()
        self._handed.clear()
        if self._relay is not None:
            self._relay.close()
            self._relay = None

    def answer(self, channel: socket.socket) -> bool:
        """Read one request from the channel and answer it. False once the channel is useless."""
        try:
            request, fds = wire.receive(channel)
        except wire.WireError:
            return False
        for fd in fds:  # a data part has nothing to hand over
            socket.close(fd)
        reply, connection = self._connect(request)
        end = self._behind_the_relay(connection) if connection else None
        try:
            wire.send(channel, reply, (end.fileno(),) if end else ())
        except (OSError, wire.WireError):
            return False
        return True

    def _behind_the_relay(self, connection: socket.socket) -> socket.socket:
        """Keep a connected socket in the service. Return the end of a pair to hand over."""
        if self._relay is None:
            self._relay = Relay()
        end = self._relay.join(connection)
        self._handed.append(end)  # closed by `close`, after the data part has its own
        return end

    def _connect(self, request: dict[str, Any]) -> tuple[dict[str, Any], socket.socket | None]:
        host: Any = request.get("host")
        port: Any = request.get("port")
        family: Any = request.get("family")
        if not (
            isinstance(host, str)
            and 0 < len(host) <= MAX_HOST_LENGTH
            and _is_port(port)
            and family in TCP
        ):
            return {"ok": False, "error": "unusable request"}, None
        name = host.lower().rstrip(".")
        if not self._allows(name, int(port)):
            self._note_denied(name)
            return {"ok": False, "denied": True}, None
        self._count += 1
        if self._count > MAX_CONNECTIONS:
            return {"ok": False, "error": "too many connections"}, None
        return self._open(name, int(port), int(family), self._timeout(request.get("timeout_s")))

    def _allows(self, name: str, port: int) -> bool:
        if is_loopback(name):
            return self._loopback
        own = port == OWN_PORT and is_name(name) and name in self._own
        return own or host_matches(name, self._hosts)

    def _note_denied(self, name: str) -> None:
        if len(self.denied) < DENIED_MAX and name not in self.denied:
            self.denied.append(name)

    def _timeout(self, wanted: Any) -> float:
        left = self._deadline - time.monotonic()
        usable = isinstance(wanted, (int, float)) and not isinstance(wanted, bool) and wanted > 0
        # The smaller one first: a whole number of 400 digits is no float at all.
        return max(0.0, min(float(min(wanted, MAX_TIMEOUT_S)) if usable else MAX_TIMEOUT_S, left))

    def _reachable(self, address: str, own: bool) -> bool:
        """Tell whether an address may be connected: on the internet, or loopback in tests.

        For a host the user named (`own`) not in a network of this machine either.
        """
        ip = ipaddress.ip_address(address.split("%", 1)[0])
        if own and any(_carried(ip) in network for network in self._home):
            return False
        return on_the_internet(ip) or (self._loopback and ip.is_loopback)

    def _open(
        self, name: str, port: int, family: int, timeout_s: float
    ) -> tuple[dict[str, Any], socket.socket | None]:
        """Resolve and connect within `timeout_s` together, however many addresses there are."""
        end = time.monotonic() + timeout_s
        if timeout_s <= 0:
            return {"ok": False, "timeout": True}, None
        lookup = LOOKUPS.submit(socket.getaddrinfo, name, port, family, socket.SOCK_STREAM)
        try:
            found = lookup.result(timeout=timeout_s)
        except concurrent.futures.TimeoutError:
            lookup.cancel()  # still waiting for a worker: then it never starts
            return {"ok": False, "timeout": True}, None
        except (OSError, ValueError):  # ValueError: a name the resolver does not even take
            return {"ok": False, "error": "name not found"}, None
        own = name in self._own
        addresses = [entry[4] for entry in found if self._reachable(str(entry[4][0]), own)]
        if not addresses:
            self._note_denied(f"{name} (not on the internet)")
            return {"ok": False, "denied": True}, None
        reply: dict[str, Any] = {"ok": False, "timeout": True}
        for address in addresses:
            left = end - time.monotonic()
            if left <= 0:
                break
            connection = socket.socket(family, socket.SOCK_STREAM)
            connection.settimeout(left)
            try:
                connection.connect(address)
            except socket.timeout:
                reply = {"ok": False, "timeout": True}
            except OSError as error:
                reply = {"ok": False, "error": error.strerror or "no connection"}
            else:
                connection.settimeout(None)
                return {"ok": True}, connection
            connection.close()
        return reply, None


def _is_port(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value in PORTS


def _carried(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Return the IPv4 address in an IPv4 mapped or NAT64 address, else the address itself."""
    if isinstance(ip, ipaddress.IPv6Address) and any(ip in net for net in CARRYING_IPV4):
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip


def on_the_internet(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Tell whether an address is on the internet, by the lists of the broker, not by `is_global`.

    IPv4 is everything outside the special-purpose blocks. IPv6 is Global Unicast only, without
    documentation, 6to4 and the protocol assignments. IPv4 mapped and NAT64 addresses are judged
    by the IPv4 address in them: with DNS64 in the home network a declared host could point there.
    """
    if isinstance(ip, ipaddress.IPv6Address):
        if not any(ip in net for net in CARRYING_IPV4):
            return ip in GLOBAL_UNICAST and not any(ip in net for net in REFUSED_IPV6)
        ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return not any(ip in net for net in REFUSED_IPV4)
