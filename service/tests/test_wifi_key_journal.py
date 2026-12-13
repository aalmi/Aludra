"""The key of a Wi-Fi network reaches neither the process list nor the journal.

The journal goes into the diagnosis report, which a user may attach to a public issue.
"""

from __future__ import annotations

import contextlib
import io
import sys

from service.frame_service.system import commands
from service.tests import test_system_wifi as wifi_tests

KEY = "0123456789abcdef" * 4


class KeyTest(wifi_tests.WifiCase):
    """Without the control socket the key is not sent, and a program that hangs is named only."""

    def test_the_key_never_goes_to_wpa_cli(self) -> None:
        asked: list[tuple[str, ...]] = []

        def command(*arguments: str, timeout_s: float = 15) -> str:  # noqa: ARG001 - as output_of
            asked.append(arguments)
            return "OK\n"

        self.wifi.command = command
        with contextlib.redirect_stdout(io.StringIO()) as said:
            answer = self.wifi.ask("wlan0", f"SET_NETWORK 3 psk {KEY}")
        self.assertEqual((answer, asked), ("", []), "nothing started with the key")
        self.assertNotIn(KEY, said.getvalue())
        self.assertIn("psk not sent", said.getvalue())
        self.assertEqual(self.wifi.ask("wlan0", "SET_NETWORK 3 priority 2"), "OK\n")
        self.assertEqual(asked, [("wpa_cli", "-i", "wlan0", "set_network", "3", "priority", "2")])

    def test_a_program_that_takes_too_long_is_named_without_its_arguments(self) -> None:
        sleeping = (sys.executable, "-c", "import time; time.sleep(5)", KEY)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(commands.output_of(*sleeping, timeout_s=0.2), "")
            self.assertFalse(commands.succeeds(*sleeping[:3], "x" + KEY, timeout_s=0.2))
        lines = said.getvalue()
        self.assertNotIn(KEY, lines)
        self.assertEqual(lines.count(f"run {sys.executable}: TimeoutError: no end after 0.2 s"), 1)
