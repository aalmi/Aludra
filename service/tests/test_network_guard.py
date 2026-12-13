"""The unit run itself is kept away from the internet (`tests/lib/network_guard.py`)."""

from __future__ import annotations

import socket
import unittest

DOCUMENTATION_ADDRESS = "93.184.215.14"  # an address on the internet, nothing is sent to it


class UnitRunIsGuarded(unittest.TestCase):
    """Every test module runs behind the guard: also the broker that connects for data parts."""

    def test_an_address_on_the_internet_is_refused(self) -> None:
        with self.assertRaisesRegex(ConnectionRefusedError, "test guard"):
            socket.create_connection((DOCUMENTATION_ADDRESS, 443), timeout=1)
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(probe.close)
        with self.assertRaisesRegex(ConnectionRefusedError, "test guard"):
            probe.connect_ex((DOCUMENTATION_ADDRESS, 443))

    def test_a_name_is_not_looked_up(self) -> None:
        with self.assertRaisesRegex(socket.gaierror, "test guard"):
            socket.getaddrinfo("example.org", 443)

    def test_this_machine_stays_open(self) -> None:
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        with socket.create_connection(listener.getsockname(), timeout=5):
            pass
        self.assertTrue(socket.getaddrinfo("localhost", 80))


if __name__ == "__main__":
    unittest.main()
