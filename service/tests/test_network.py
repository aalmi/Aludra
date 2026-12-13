"""The way into the network: read from the routing tables of the kernel, and watched."""

from __future__ import annotations

import os
import time
import unittest
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.system.network import Network
from service.tests import system_samples as samples
from tests.lib.temp import temp_dir

HEADING = "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
LOCAL_V4 = "wlan0\t00B2A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF\t0\t0\t0\n"
DEFAULT_V4 = "wlan0\t00000000\t01B2A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0\n"
# The cable to a computer: an address and a route to that computer, nothing beyond.
CABLE_V4 = "usb0\t0037370A\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n"
ZEROS = "0" * 32
REJECT_V6 = f"{ZEROS} 00 {ZEROS} 00 {ZEROS} ffffffff 00000001 00000000 00200200       lo\n"
LOCAL_V6 = f"fe80{'0' * 28} 40 {ZEROS} 00 {ZEROS} 00000100 00000001 00000000 00000001    wlan0\n"
DEFAULT_V6 = f"{ZEROS} 00 {ZEROS} 00 fe80{'0' * 27}1 00000400 00000001 00000000 00450003    wlan0\n"


class NetworkTest(unittest.TestCase):
    """Online means: a default route exists. Only a known absence counts as offline."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.v4 = self.folder / "route"
        self.v6 = self.folder / "ipv6_route"
        self.network = Network(False, self.v4, self.v6)

    def online(self, v4: str | None, v6: str | None) -> bool:
        for path, text in ((self.v4, v4), (self.v6, v6)):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
        return self.network.online()

    def test_right_after_switching_on(self) -> None:
        self.assertFalse(self.online(HEADING, REJECT_V6))
        self.assertFalse(self.online(HEADING + CABLE_V4, REJECT_V6 + LOCAL_V6))
        self.assertFalse(self.online(HEADING + LOCAL_V4, None), "an address is not a way out")
        self.assertFalse(self.online("", ""))

    def test_connected(self) -> None:
        self.assertTrue(self.online(HEADING + LOCAL_V4 + DEFAULT_V4, REJECT_V6))
        self.assertTrue(self.online(HEADING + CABLE_V4 + DEFAULT_V4, None))
        self.assertTrue(self.online(HEADING, REJECT_V6 + DEFAULT_V6 + LOCAL_V6), "IPv6 only")
        self.assertTrue(self.online(None, DEFAULT_V6))

    def test_route_that_is_down_does_not_count(self) -> None:
        down = DEFAULT_V4.replace("\t0003\t", "\t0002\t")
        self.assertFalse(self.online(HEADING + down, REJECT_V6))

    def test_unknown_counts_as_online(self) -> None:
        self.assertTrue(self.online(None, None), "no table to read: do not hold anything back")
        self.assertTrue(Network(True, self.v4, self.v6).online(), "test mode")
        self.assertFalse(self.online(HEADING, None))
        self.assertTrue(Network(True, self.v4, self.v6).online(), "test mode, whatever the table")

    def test_watch_tells_every_time_the_network_appears(self) -> None:
        tables = [HEADING, HEADING, HEADING + DEFAULT_V4, HEADING + DEFAULT_V4, HEADING]
        tables += [HEADING + DEFAULT_V4]
        appeared: list[int] = []
        rounds = iter(range(len(tables)))

        def next_round(_seconds: float) -> None:
            number = next(rounds, None)
            if number is None:
                raise SystemExit  # ends the endless loop of the watcher
            self.v4.write_text(tables[number])

        self.network.on_online = lambda: appeared.append(len(appeared))
        self.v4.write_text(HEADING)
        with (
            mock.patch.object(time, "sleep", next_round),
            self.assertRaises(SystemExit),
        ):
            samples.printed(self.network.watch)
        self.assertEqual(appeared, [0, 1], "once per return, not once per look")

    def test_watch_tells_at_the_start_if_the_network_is_there(self) -> None:
        self.v4.write_text(HEADING + DEFAULT_V4)
        appeared: list[bool] = []
        self.network.on_online = lambda: appeared.append(True)
        with (
            mock.patch.object(time, "sleep", side_effect=SystemExit),
            self.assertRaises(SystemExit),
        ):
            samples.printed(self.network.watch)
        self.assertEqual(appeared, [True])
        Network(True, self.v4, self.v6).watch()  # test mode: returns at once

    def test_journal_says_when_the_network_comes_and_goes(self) -> None:
        tables = iter([HEADING + DEFAULT_V4, HEADING + DEFAULT_V4, HEADING])

        def next_round(_seconds: float) -> None:
            table = next(tables, None)
            if table is None:
                raise SystemExit
            self.v4.write_text(table)

        self.v4.write_text(HEADING)

        def watch() -> None:
            with (
                mock.patch.object(time, "sleep", next_round),
                self.assertRaises(SystemExit),
            ):
                self.network.watch()

        _, lines = samples.printed(watch)
        self.assertEqual(lines, ["network: connected", "network: no connection"])


class WiringTest(unittest.TestCase):
    """The service hands the view of the network to those who fetch, and wakes them."""

    def test_app(self) -> None:
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(temp_dir(self))}):
            app = App(Paths.from_environment())
        self.assertEqual(app.plugins.online, app.network.online)
        self.assertEqual(app.places.online, app.network.online)
        with (
            mock.patch.object(app.plugins, "network_restored") as plugins,
            mock.patch.object(app.places, "resume") as places,
        ):
            app.network.on_online()
            app.network.on_online()
        plugins.assert_called_once_with()
        places.assert_called_once_with()
