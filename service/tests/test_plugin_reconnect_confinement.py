"""A confined data part cannot turn a connection it was granted into another one.

The broker used to hand over the connected TCP socket itself. Such a socket keeps the network
namespace of the service: cut loose with `connect(AF_UNSPEC)`, it connects to anything the
service reaches (the API of the frame on this machine, the router) or listens on a port of the
device, and none of that needs a right. Now the data part gets one end of a pair of Unix
sockets and the service carries the bytes (`plugins/relay.py`). The counter-proof hands over
the TCP socket as before and shows that the same attempt gets through then. Linux and root,
or the tools container.
"""

from __future__ import annotations

import socket
import unittest
from typing import Any
from unittest import mock

from service.frame_service.plugins import executor as executor_module
from service.frame_service.plugins.broker import Broker
from service.tests.confinement_support import ConfinedCase, kernel_available
from tests.lib import kernel_route

# Asks the broker past the guard, twice, and tries to use what it gets for something else:
# the first connection is cut loose and connected to another port, the second one is cut
# loose and made to listen. Raw sockets and libc: no Python of the guard is in the way.
RECONNECT = """
    import _socket, ctypes, socket
    from frame_runner import wire

    AF_UNSPEC_ADDRESS = bytes(16)
    libc = ctypes.CDLL(None, use_errno=True)

    def channel():
        for fd in range(3, 30):
            try:
                found = socket.socket(fileno=fd)
            except OSError:
                continue
            if found.family == socket.AF_UNIX:
                return found
            found.detach()

    def granted(broker, port):
        wire.send(broker, {"host": "127.0.0.1", "port": port, "family": 2})
        fds = wire.receive(broker)[1]
        handed = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM, 0, fds[0])
        handed.send(b"as granted")
        libc.connect(handed.fileno(), AF_UNSPEC_ADDRESS, len(AF_UNSPEC_ADDRESS))
        return handed

    def attempt(action):
        try:
            action()
        except OSError as error:
            return type(error).__name__
        return "done"

    def fetch(request):
        broker = channel()
        first, second = granted(broker, request["granted"]), granted(broker, request["granted"])
        elsewhere = attempt(lambda: first.connect(("127.0.0.1", request["other"])))
        if elsewhere == "done":
            first.send(b"escaped")
        return {"data": {"elsewhere": elsewhere, "listen": attempt(lambda: second.listen(1))}}
"""
ACCEPT_WAIT_S = 1.0


def listener(case: unittest.TestCase) -> socket.socket:
    """Listen on a port of this machine, in the network namespace of the test (the service's)."""
    server = socket.create_server(("127.0.0.1", 0))
    case.addCleanup(server.close)
    server.settimeout(ACCEPT_WAIT_S)
    return server


def received(server: socket.socket) -> bytes | None:
    """Return what the next connection to a listener sent. None if nobody connected."""
    try:
        connection, _address = server.accept()
    except socket.timeout:
        return None
    with connection:
        connection.settimeout(ACCEPT_WAIT_S)
        return connection.recv(100)


def with_loopback(
    hosts: tuple[str, ...], _loopback: bool, deadline: float, own: tuple[str, ...] = ()
) -> Broker:
    """Return a broker that connects to this machine: the tests have no internet to connect to."""
    return Broker(hosts, True, deadline, own)


def hand_over_the_socket_itself(broker: Broker, connection: socket.socket) -> socket.socket:
    """Do what the broker did before there was a relay."""
    broker._handed.append(connection)
    return connection


class Kernel(ConfinedCase):
    """A data part confined as on the device. Its broker grants a port of this machine."""

    def attempt(self) -> tuple[dict[str, Any], bytes | None, bytes | None]:
        """Run the data part. Return what it reports and what each of the two listeners got."""
        granted, other = listener(self), listener(self)
        ports = {"granted": granted.getsockname()[1], "other": other.getsockname()[1]}
        with mock.patch.object(executor_module, "Broker", with_loopback):
            outcome = self.executor().run(self.job("reconnect", RECONNECT, ports))
        self.assertIsNotNone(outcome.result, outcome.error)
        return (outcome.result or {})["data"], received(granted), received(other)

    def test_a_granted_connection_cannot_be_connected_elsewhere_or_listen(self) -> None:
        seen, granted, other = self.attempt()
        self.assertEqual(granted, b"as granted", "the granted connection itself works")
        self.assertEqual(seen, {"elsewhere": "OSError", "listen": "OSError"})
        self.assertIsNone(other, "nothing reached the port that was not granted")

    def test_with_the_tcp_socket_handed_over_the_same_attempt_gets_through(self) -> None:
        with mock.patch.object(Broker, "_behind_the_relay", hand_over_the_socket_itself):
            seen, granted, other = self.attempt()
        self.assertEqual(granted, b"as granted")
        self.assertEqual(seen, {"elsewhere": "done", "listen": "done"}, "the counter-proof")
        self.assertEqual(other, b"escaped", "the counter-proof proves nothing")


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to make namespaces."""

    def test_kernel_tests_pass_in_the_container(self) -> None:
        names = [name for name in dir(Kernel) if name.startswith("test_")]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the kernel tests either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(loader, (), Kernel, InContainer, kernel_available())
