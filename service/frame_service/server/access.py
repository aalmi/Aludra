"""Who may talk to the service: the device itself and the home network, not foreign web pages.

Who may use the API at all is decided by pairing (`pairing/`). These checks come first and
hold for paired browsers too: they keep out a browser that acts for a foreign page: such a page
could bend a name of its own to the tablet's address (DNS rebinding) or post to it
blindly. A request must therefore use one of the frame's own names or a plain address, and
an `Origin` must match the `Host`.

The frame is found by its host name through mDNS (`aludra.local`, answered by
systemd-resolved). Where two devices of that name share a network, resolved gives way and
goes on under the name with a number at its end (`aludra2.local`). That name is the
frame's own then, and is asked from resolved (`published_name`).
"""

from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from .. import journal
from ..system.commands import output_of

FIXED_NAMES = frozenset({"localhost", "aludra", "aludra.local"})
# A Host header with a port: an address in brackets (IPv6), or a name or address without colon.
BRACKETED = re.compile(r"\[([^\[\]]*)\](?::[0-9]*)?")
WITH_PORT = re.compile(r"([^:\[\]]*):[0-9]*")
RESOLVER_FILE = Path("/etc/resolv.conf")
MAX_AGE_S = 60
# The name systemd-resolved answers to right now. The property is called after LLMNR, but
# resolved keeps one name for LLMNR and mDNS and changes both together after a conflict
# (LLMNR itself is switched off: rootfs/etc/systemd/resolved.conf.d/aludra.conf).
PUBLISHED_NAME = (
    "busctl",
    "--timeout=2",
    "get-property",
    "org.freedesktop.resolve1",
    "/org/freedesktop/resolve1",
    "org.freedesktop.resolve1.Manager",
    "LLMNRHostname",
)
PUBLISHED_TIMEOUT_S = 3
PUBLISHED_ANSWER = re.compile(r's "([a-z0-9-]{1,63})"\s*')
DIGITS = "0123456789"

FOREIGN_NAME, FOREIGN_ORIGIN = "name", "origin"


def published_name(host: str, ask: Callable[..., str] = output_of) -> str:
    """Return the name the frame answers to in mDNS, '' if resolved does not tell a usable one.

    Only the host name with another number at its end counts, which is all resolved ever
    makes of it. Whatever else came back would not be taken for a name of the frame: the
    list of own names is what keeps bent names out, so nothing enters it unchecked.
    """
    found = PUBLISHED_ANSWER.fullmatch(ask(*PUBLISHED_NAME, timeout_s=PUBLISHED_TIMEOUT_S).lower())
    stem = host.partition(".")[0].rstrip(DIGITS)
    if not found or not stem:
        return ""
    name = found.group(1)
    return name if name.rstrip(DIGITS) == stem and name != stem else ""


class OwnNames:
    """The names under which the frame is addressed in the home network."""

    def __init__(self, published: Callable[[str], str] | None = published_name) -> None:
        """Create the list. It is put together on first use and renewed every minute.

        `published(host)` tells the name in mDNS. None where there is no resolved to ask (tests).
        """
        self._lock = threading.Lock()
        self._known: tuple[float, frozenset[str]] = (0.0, FIXED_NAMES)
        self._published = published
        self._renewing = False

    def _search_domains(self) -> list[str]:
        try:
            lines = RESOLVER_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as error:
            journal.note("read resolv.conf", error, missing_ok=True)  # no network, no file
            return []
        fields = [line.split() for line in lines]
        listed = [entry[1:] for entry in fields if entry and entry[0] in ("search", "domain")]
        return [domain.strip(".").lower() for domains in listed for domain in domains]

    def _collect(self) -> frozenset[str]:
        names = set(FIXED_NAMES)
        try:
            host = socket.gethostname().lower()
        except OSError as error:
            journal.note("host name", error)
            host = ""
        names |= {host, self._published(host) if self._published and host else ""} - {""}
        names |= {name.split(".")[0] + ".local" for name in names}
        hosts = {name.split(".")[0] for name in names if name != "localhost"}
        names |= {f"{host}.{domain}" for host in hosts for domain in self._search_domains()}
        return frozenset(names)

    def get(self) -> frozenset[str]:
        """Return the fixed names, the host name and the name in mDNS, bare and with endings.

        The endings are `.local` and the search domains of the network. Renewing asks another
        program, so only the first use waits for it. Later the request that finds the list
        old renews it while the others go on with the old one.
        """
        with self._lock:
            checked_at, names = self._known
            if checked_at and (self._renewing or time.monotonic() - checked_at <= MAX_AGE_S):
                return names
            if not checked_at:
                names = self._collect()
                self._known = (time.monotonic(), names)
                return names
            self._renewing = True
        try:
            names = self._collect()
        finally:
            with self._lock:
                self._known = (time.monotonic(), names)
                self._renewing = False
        return names


def host_name(host_header: str) -> str:
    """Return the name or address in a Host header, without port, brackets and final dot.

    Only a port may follow the name or the brackets. Anything else is returned as it came,
    which is neither an address nor a name of the frame: "[::1]evil.example" must not count
    as the address in its brackets.
    """
    name = host_header.strip().lower()
    found = BRACKETED.fullmatch(name) or WITH_PORT.fullmatch(name)
    return (found.group(1) if found else name).rstrip(".")


def verdict(method: str, host: str | None, origin: str | None, names: frozenset[str]) -> str:
    """Judge a request by its Host and Origin headers.

    Returns '' if it may pass, FOREIGN_NAME if it came under a name that is not the
    frame's, FOREIGN_ORIGIN if a foreign page sent it.
    """
    if host is None:
        # no browser (every browser sends Host), with an Origin it would be an odd one
        return FOREIGN_ORIGIN if origin is not None else ""
    name = host_name(host)
    try:
        ipaddress.ip_address(name)  # called by address: no bent name can be behind it
    except ValueError:
        if name not in names:
            return FOREIGN_NAME
    checked = origin is not None and (method != "GET" or origin != "null")
    if checked and _origin_host(str(origin)) != host.strip().lower():
        return FOREIGN_ORIGIN
    return ""


def _origin_host(origin: str) -> str | None:
    """Return host and port of an Origin header in lower case. None if it is no address."""
    try:
        return urlsplit(origin).netloc.lower()
    except ValueError:  # "http://[": brackets that hold no address
        return None
