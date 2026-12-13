"""The sign of life for the watchdog of systemd (`system/watchdog.py`)."""

from __future__ import annotations

import http.server
import os
import socket
import threading
import unittest
from typing import Any
from unittest import mock

from service.frame_service import journal
from service.frame_service.system import watchdog
from service.frame_service.system.watchdog import Watchdog
from tests.lib.temp import temp_dir


def listen(case: unittest.TestCase, address: str) -> socket.socket:
    """Return a datagram socket bound to the address, as systemd holds it."""
    receiver = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    case.addCleanup(receiver.close)
    receiver.bind(address)
    receiver.settimeout(5)
    return receiver


class Period(unittest.TestCase):
    """systemd says through the environment whether and how closely it watches."""

    def test_period_in_seconds(self) -> None:
        self.assertEqual(watchdog.period_s({"WATCHDOG_USEC": "180000000"}), 180.0)
        mine = {"WATCHDOG_USEC": "3000000", "WATCHDOG_PID": str(os.getpid())}
        self.assertEqual(watchdog.period_s(mine), 3.0)

    def test_not_watched(self) -> None:
        for environment in (
            {},
            {"WATCHDOG_USEC": "0"},
            {"WATCHDOG_USEC": "soon"},
            {"WATCHDOG_USEC": "3000000", "WATCHDOG_PID": "1"},  # meant for another process
        ):
            self.assertIsNone(watchdog.period_s(environment), environment)


class Notify(unittest.TestCase):
    """The message is one datagram on the socket systemd names, also an abstract one."""

    def test_message_reaches_the_socket(self) -> None:
        path = str(temp_dir(self) / "notify")
        receiver = listen(self, path)
        self.assertTrue(watchdog.notify("WATCHDOG=1", {"NOTIFY_SOCKET": path}))
        self.assertEqual(receiver.recv(100), b"WATCHDOG=1")

    @unittest.skipUnless(hasattr(socket, "AF_NETLINK"), "abstract sockets exist on Linux only")
    def test_abstract_socket(self) -> None:
        name = f"aludra-watchdog-{os.getpid()}"
        receiver = listen(self, "\0" + name)
        self.assertTrue(watchdog.notify("WATCHDOG=1", {"NOTIFY_SOCKET": "@" + name}))
        self.assertEqual(receiver.recv(100), b"WATCHDOG=1")

    def test_nobody_to_tell(self) -> None:
        self.assertFalse(watchdog.notify("WATCHDOG=1", {}))
        missing = str(temp_dir(self) / "gone")
        with mock.patch.object(journal, "note") as noted:
            self.assertFalse(watchdog.notify("WATCHDOG=1", {"NOTIFY_SOCKET": missing}))
        noted.assert_called_once()


class Pairing(http.server.BaseHTTPRequestHandler):
    """Answers like the service at /api/v2/pairing."""

    def do_GET(self) -> None:
        """Answer 200 for the route the watchdog asks, 404 for any other."""
        self.send_response(200 if self.path == "/api/v2/pairing" else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Write nothing."""


class Rounds(unittest.TestCase):
    """A sign is sent only after a round through state and web server that worked."""

    def serve(self) -> int:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pairing)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return int(server.server_address[1])

    def test_round_through_state_and_web_server(self) -> None:
        built: list[int] = []
        dog = Watchdog(self.serve(), lambda: built.append(1), {})
        self.assertTrue(dog.round_works(5))
        self.assertEqual(built, [1])

    def test_web_server_that_does_not_answer(self) -> None:
        silent = socket.create_server(("127.0.0.1", 0))  # accepts, never answers
        self.addCleanup(silent.close)
        self.assertFalse(Watchdog(silent.getsockname()[1], dict, {}).round_works(0.3))

    def test_signs_while_it_works_none_while_it_hangs(self) -> None:
        path = str(temp_dir(self) / "notify")
        receiver = listen(self, path)
        environment = {"WATCHDOG_USEC": "300000", "NOTIFY_SOCKET": path}
        hang = threading.Event()
        self.addCleanup(hang.set)
        rounds: list[int] = []

        def build() -> None:
            rounds.append(1)
            if len(rounds) > 2:
                hang.wait()

        dog = Watchdog(self.serve(), build, environment)
        threading.Thread(target=dog.watch, daemon=True).start()
        self.assertEqual([receiver.recv(100) for _ in range(2)], [b"WATCHDOG=1"] * 2)
        receiver.settimeout(0.5)
        with self.assertRaises(socket.timeout):
            receiver.recv(100)

    def test_nothing_runs_unwatched(self) -> None:
        dog = Watchdog(1, mock.Mock(side_effect=AssertionError("no round")), {})
        dog.watch()  # returns at once


if __name__ == "__main__":
    unittest.main()
