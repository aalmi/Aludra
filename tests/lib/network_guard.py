"""Keeps code under test away from the internet.

The service fetches everything through an opener of urllib. Once installed, the guard lets
requests to the loopback interface through, sends the place search to the mock when the
service was not told its address (ALUDRA_GEOCODING), and refuses everything else.

Below urllib it guards the sockets of the process: the connection broker of the service
connects for the data parts of plugins, which run in processes of their own. A connection to
an address on the internet and the lookup of a name are refused. This machine and the home
network stay open (a test may ask the service from a second address of its own).
"""

from __future__ import annotations

import ipaddress
import os
import socket
import urllib.request
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.error import URLError
from urllib.parse import urlsplit

GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
LOOPBACK = ("127.0.0.1", "localhost", "::1")
LOCAL_NAMES = (None, "", b"", "localhost", b"localhost")
_original = urllib.request.OpenerDirector.open
_connect = socket.socket.connect
_connect_ex = socket.socket.connect_ex
_getaddrinfo = socket.getaddrinfo


def _rewritten(url: str) -> str:
    replacement = os.environ.get("ALUDRA_TEST_GEOCODING")
    if replacement and url.startswith(GEOCODING):
        return replacement + url[len(GEOCODING) :]
    return url


def _guarded_open(opener: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
    is_request = isinstance(request, urllib.request.Request)
    url = _rewritten(request.full_url if is_request else str(request))
    if urlsplit(url).hostname not in LOOPBACK:
        _note(url)
        raise URLError(f"test guard: no network access to {url}")
    if is_request:
        request.full_url = url
        return _original(opener, request, *args, **kwargs)
    return _original(opener, url, *args, **kwargs)


def _note(target: str) -> None:
    log = os.environ.get("ALUDRA_TEST_BLOCKED_LOG")
    if log:
        with Path(log).open("a", encoding="utf-8") as file:
            file.write(target + "\n")


def _address(host: object) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Return the address a host is written as. None for a name."""
    text = host.decode() if isinstance(host, bytes) else str(host)
    try:
        return ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return None


def _is_local(host: object) -> bool:
    """Tell whether a host is this machine or the home network: an address that is not global."""
    if host in LOCAL_NAMES:
        return True
    address = _address(host)
    return address is not None and not address.is_global  # a name would ask the network


def _guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    if host not in LOCAL_NAMES and _address(host) is None:
        _note(f"lookup {host}")
        raise socket.gaierror(socket.EAI_NONAME, f"test guard: no name lookup of {host}")
    return _getaddrinfo(host, *args, **kwargs)


def _checked(address: Any) -> None:
    """Refuse an address of the internet. A path (Unix socket) is no address on the network."""
    if isinstance(address, tuple) and address and not _is_local(address[0]):
        _note(f"connect {address[0]}")
        raise ConnectionRefusedError(f"test guard: no network access to {address[0]}")


def _guarded_connect(self: socket.socket, address: Any) -> None:
    _checked(address)
    _connect(self, address)


def _guarded_connect_ex(self: socket.socket, address: Any) -> int:
    _checked(address)
    return _connect_ex(self, address)


def install() -> None:
    """Guard this process. Call before importing the service."""
    mock.patch.object(urllib.request.OpenerDirector, "open", _guarded_open).start()
    mock.patch.object(socket, "getaddrinfo", _guarded_getaddrinfo).start()
    mock.patch.object(socket.socket, "connect", _guarded_connect).start()
    mock.patch.object(socket.socket, "connect_ex", _guarded_connect_ex).start()
