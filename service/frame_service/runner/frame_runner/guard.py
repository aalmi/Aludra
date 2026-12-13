"""Connections of a data part go through the broker of the service, and only to declared hosts.

On the device the process of a data part sits in a network namespace of its own that has no
network at all (`confinement`): the only way out is the broker, which resolves the name,
checks it against `plugin.json`, connects and hands back one end of a pair of Unix sockets.
The service carries the bytes between that end and the source. The socket of the network
itself never gets here, so nothing a data part does with its end leads anywhere else. The
guard here makes the usual Python ways of connecting (`socket.create_connection`,
`http.client`, `urllib`) use that way, so a plugin needs nothing special. Where the process
is not confined (tests, development), the guard is the only check: it catches honest
mistakes, nothing more.
"""

from __future__ import annotations

import errno
import os
import socket
import threading
from typing import Any

from frame_kit.hosts import host_matches

# What "this machine" is has one definition, in the kit. The broker takes it from here.
from frame_kit.hosts import is_loopback as is_loopback  # noqa: PLC0414 - handed on

from . import wire

TCP = (socket.AF_INET, socket.AF_INET6)
DEFAULT_TIMEOUT_S = 15.0
# The one port of a host the user named (an own feed): https.
OWN_PORT = 443


class NetworkGuard:
    """Lets the plugin reach only the hosts its description names, through the broker."""

    def __init__(
        self,
        hosts: list[str],
        loopback: bool,
        broker: socket.socket | None,
        own_hosts: list[str] | None = None,
    ) -> None:
        """Create a guard for the given host names (entries as `frame_kit.hosts` reads them).

        `broker` is the channel to the service. Without it no connection is possible.
        `own_hosts` are names the user gave (the host of an own feed): each one only as it is,
        never as a pattern, and only on port 443.
        """
        self._hosts = [host.lower().rstrip(".") for host in hosts]
        self._own = frozenset(own_hosts or ())
        self._loopback = loopback
        self._broker = broker
        # One question and its answer at a time: threads of the data part share the channel,
        # and two questions at once would mix up the answers (and break the channel).
        self._asking = threading.Lock()
        self.denied: list[str] = []

    def allows(self, host: str, port: int | None = None) -> bool:
        """Tell whether a host name is declared (or loopback, where that is allowed).

        A name the user gave counts on port 443 (any port while `port` is not known yet).
        """
        name = host.lower().rstrip(".")
        if is_loopback(name):
            return self._loopback
        own = name in self._own and port in (None, OWN_PORT)
        return own or host_matches(name, self._hosts)

    def _refuse(self, target: str) -> None:
        if target not in self.denied:
            self.denied.append(target)
        raise PermissionError(f"host not named in plugin.json: {target}")

    def _getaddrinfo(
        self, host: Any, port: Any, family: int = 0, kind: int = 0, *_rest: Any, **_options: Any
    ) -> list[Any]:
        """Answer name resolution without resolving: the broker does that when connecting.

        The address handed out is the name itself, so `connect` knows which host is meant.
        """
        name = host.decode() if isinstance(host, bytes) else str(host)
        number = socket.getservbyname(port) if isinstance(port, str) else int(port or 0)
        if not self.allows(name, number):
            self._refuse(name)
        families = [family] if family in TCP else list(TCP)
        if kind not in (0, socket.SOCK_STREAM):
            raise socket.gaierror(socket.EAI_SOCKTYPE, "only TCP connections are possible")
        return [
            (one, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", _address(one, name, number))
            for one in families
        ]

    def _guarded_connect(self, connection: socket.socket, address: Any) -> None:
        """Let the broker connect and put the end it hands over in the place of this socket."""
        internet = connection.family in TCP and connection.type == socket.SOCK_STREAM
        target = str(address[0]) if internet and isinstance(address, tuple) else str(address)
        port = int(address[1]) if internet and isinstance(address, tuple) else -1
        if not internet or not self.allows(target, port):
            self._refuse(target)
        timeout = connection.gettimeout()
        fd = self._ask_broker(target, port, connection.family, timeout)
        try:
            os.dup2(fd, connection.fileno())
        finally:
            os.close(fd)
        connection.settimeout(timeout)  # the new socket has its own blocking mode

    def _ask_broker(self, host: str, port: int, family: int, timeout: float | None) -> int:
        if self._broker is None:
            raise ConnectionRefusedError(errno.ECONNREFUSED, "no way into the network")
        request = {
            "host": host,
            "port": port,
            "family": int(family),
            "timeout_s": DEFAULT_TIMEOUT_S if timeout is None else timeout,
        }
        try:
            with self._asking:
                wire.send(self._broker, request)
                answer, fds = wire.receive(self._broker)
        except (wire.WireError, OSError) as error:
            raise ConnectionRefusedError(errno.ECONNREFUSED, f"broker: {error}") from None
        if answer.get("ok") is True and len(fds) == 1:
            return fds[0]
        for fd in fds:
            os.close(fd)
        if answer.get("denied") is True:
            self._refuse(host)
        if answer.get("timeout") is True:
            raise TimeoutError(errno.ETIMEDOUT, f"{host}: no connection in time")
        raise ConnectionRefusedError(errno.ECONNREFUSED, f"{host}: {answer.get('error')}")

    def install(self) -> None:
        """Replace name resolution and connecting of this process by the guarded versions."""
        guard = self

        def connect(connection: socket.socket, address: Any) -> None:
            guard._guarded_connect(connection, address)

        def connect_ex(connection: socket.socket, address: Any) -> int:
            try:
                guard._guarded_connect(connection, address)
            except OSError as error:
                return error.errno or errno.ECONNREFUSED
            return 0

        set_option = socket.socket.setsockopt

        def setsockopt(connection: socket.socket, level: int, *option: Any) -> None:
            # What `http.client` and others set on a TCP connection (TCP_NODELAY, keep-alive
            # times) means nothing to the pair of Unix sockets a connection is here. The real
            # connection belongs to the service. Options of the socket itself still count.
            try:
                set_option(connection, level, *option)
            except OSError:
                if level == socket.SOL_SOCKET or not _through_broker(connection):
                    raise

        socket.socket.setsockopt = setsockopt  # type: ignore[method-assign,assignment]
        socket.getaddrinfo = self._getaddrinfo  # type: ignore[assignment]  # same calls
        socket.socket.connect = connect  # type: ignore[method-assign,assignment]
        socket.socket.connect_ex = connect_ex  # type: ignore[method-assign,assignment]


def _through_broker(connection: socket.socket) -> bool:
    """Tell whether a TCP socket of Python is by now the end the broker handed over."""
    if connection.family not in TCP:
        return False
    try:
        return isinstance(connection.getsockname(), (str, bytes))  # the address of a Unix socket
    except OSError:
        return False


def _address(family: int, host: str, port: int) -> tuple[Any, ...]:
    return (host, port) if family == socket.AF_INET else (host, port, 0, 0)
