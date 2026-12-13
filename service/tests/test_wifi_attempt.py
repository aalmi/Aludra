"""Connecting to and forgetting networks over the control socket of an imitated wpa_supplicant."""

from __future__ import annotations

import os
import time
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service import journal
from service.frame_service.known_networks import MAX_KNOWN, CredentialsError, Network
from service.frame_service.system import wifi, wifi_attempt
from service.frame_service.system.wifi import UnknownNetworkError, Wifi
from service.tests import system_samples as samples
from service.tests.fake_supplicant import FakeSupplicant
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

HOME = Network("Heimnetz", "erfundenes-kennwort")
GUESTS = Network("Gastnetz", "sommer-2026")
OPEN = Network("Leseecke")
NOW = 1795600000


class AttemptCase(unittest.TestCase):
    """A Wi-Fi control talking to the stand-in. Directories are short relative paths."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        journal._last_note.clear()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)  # Unix socket paths are short, relative ones always fit
        for name in ("run", "wpa"):
            Path(name).mkdir()
        self.secrets = samples.secret_store(Path())
        self.wifi = Wifi(Path("wpa"), Path("run"), Path("card"), self.secrets, test=False)
        self.supplicant = FakeSupplicant(Path("wpa"))
        self.addCleanup(self.supplicant.close)
        self.clock = NOW
        self.wifi.attempts.clock = lambda: self.clock
        patches = (
            mock.patch.object(self.wifi, "interface", return_value="wlan0"),
            mock.patch.object(wifi_attempt, "START_DELAY_S", 0),
            mock.patch.object(wifi_attempt, "CONNECT_LIMIT_S", 1.0),
            mock.patch.object(wifi_attempt, "LOOK_EVERY_S", 0.02),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def know(self, *networks: Network) -> None:
        """Start as a device that knows these networks (wifi_start configured them)."""
        self.secrets.change_wifi_networks(lambda _known: list(networks))
        self.supplicant.load(*networks)

    def known(self) -> list[tuple[str, int]]:
        return [(n.ssid, n.last_connected) for n in self.secrets.wifi_networks()]

    def finished(self) -> bool:
        """Wait until the attempt has given wpa_supplicant back its choice (or timed out)."""
        return bool(wait_until(lambda: self.supplicant.commands[-1:] == ["ENABLE_NETWORK all"]))

    def connect(self, ssid: str, password: str | None, hidden: bool | None = None) -> None:
        self.supplicant.commands.clear()
        _, lines = samples.printed(lambda: self._connect(ssid, password, hidden))
        self.journal = lines

    def _connect(self, ssid: str, password: str | None, hidden: bool | None) -> None:
        self.wifi.connect(ssid, password, hidden)
        self.assertTrue(self.finished(), self.supplicant.commands)


class ConnectTest(AttemptCase):
    """A network becomes known by a connection that came up, and only then."""

    def test_a_new_network_is_remembered_once_connected(self) -> None:
        self.know(HOME.connected_at(NOW - 100))
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        self.connect("Gastnetz", "sommer-2026")
        self.assertEqual(self.supplicant.current_name(), "Gastnetz")
        self.assertEqual(self.known(), [("Gastnetz", NOW), ("Heimnetz", NOW - 100)])
        self.assertEqual(self.secrets.wifi_networks()[0].password, "sommer-2026")
        priorities = {e.ssid: e.fields["priority"] for e in self.supplicant.entries.values()}
        self.assertEqual(priorities, {"Heimnetz": "1", "Gastnetz": "2"})
        self.assertTrue(all(entry.enabled for entry in self.supplicant.entries.values()))
        sent = "\n".join(self.supplicant.commands)
        self.assertNotIn("sommer-2026", sent, "only the derived key goes to wpa_supplicant")

    def test_a_wrong_password_adds_nothing_and_the_frame_goes_back(self) -> None:
        self.know(HOME.connected_at(NOW - 100))
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        started = time.monotonic()
        self.connect("Gastnetz", "falsches-kennwort")
        self.assertGreaterEqual(time.monotonic() - started, wifi_attempt.CONNECT_LIMIT_S)
        self.assertEqual(self.known(), [("Heimnetz", NOW - 100)])
        self.assertEqual(self.supplicant.names(), ["Heimnetz"], "the tried entry is removed")
        self.assertEqual(self.supplicant.current_name(), "Heimnetz", "back in the known network")
        self.assertIn("Wi-Fi: no connection to 'Gastnetz'", self.journal)

    def test_switching_and_back_without_the_password(self) -> None:
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS, "Leseecke": OPEN}
        self.connect("Heimnetz", HOME.password)
        self.clock += 10
        self.connect("Gastnetz", GUESTS.password)
        self.clock += 10
        self.connect("Leseecke", "")
        self.assertEqual(self.supplicant.current_name(), "Leseecke")
        self.clock += 10
        self.connect("Heimnetz", None)
        self.assertEqual(self.supplicant.current_name(), "Heimnetz")
        self.assertNotIn("ADD_NETWORK", self.supplicant.commands, "the known entry is used")
        self.assertEqual(
            self.known(), [("Heimnetz", NOW + 30), ("Leseecke", NOW + 20), ("Gastnetz", NOW + 10)]
        )
        self.assertEqual(sorted(self.supplicant.names()), ["Gastnetz", "Heimnetz", "Leseecke"])
        priorities = {e.ssid: e.fields["priority"] for e in self.supplicant.entries.values()}
        self.assertEqual(priorities, {"Heimnetz": "3", "Leseecke": "2", "Gastnetz": "1"})

    def test_a_clock_set_back_does_not_make_the_new_network_the_least_preferred(self) -> None:
        self.know(HOME.connected_at(NOW))
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        self.clock = 86_400  # an empty battery: the clock begins in 1970
        self.connect("Gastnetz", GUESTS.password)
        self.assertEqual(self.known(), [("Gastnetz", NOW + 1), ("Heimnetz", NOW)])

    def test_after_a_failure_on_the_way_every_network_is_enabled_again(self) -> None:
        self.know(HOME.connected_at(NOW - 100))
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        full = mock.patch.object(
            self.secrets, "change_wifi_networks", side_effect=OSError("disk full")
        )
        with full:
            self.connect("Gastnetz", GUESTS.password)
        self.assertTrue(all(entry.enabled for entry in self.supplicant.entries.values()))
        self.assertIn("Wi-Fi: OSError: disk full", self.journal)

    def test_a_known_network_out_of_reach_stays_known(self) -> None:
        self.know(HOME.connected_at(NOW - 100), GUESTS.connected_at(NOW - 200))
        self.supplicant.reach = {"Heimnetz": HOME}
        self.connect("Gastnetz", None)
        self.assertEqual(self.known(), [("Heimnetz", NOW - 100), ("Gastnetz", NOW - 200)])
        self.assertEqual(self.supplicant.names(), ["Heimnetz", "Gastnetz"])
        self.assertEqual(self.supplicant.current_name(), "Heimnetz")

    def test_a_new_password_for_a_known_network(self) -> None:
        old = Network("Gastnetz", "altes-kennwort", last_connected=NOW - 200)
        self.know(HOME.connected_at(NOW - 100), old)
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        self.connect("Gastnetz", "noch-falscher")
        self.assertEqual(self.secrets.wifi_networks()[1], old, "a wrong one keeps the old one")
        self.assertEqual(self.supplicant.names(), ["Heimnetz", "Gastnetz"])
        self.connect("Gastnetz", GUESTS.password)
        self.assertEqual(self.secrets.wifi_networks()[0], GUESTS.connected_at(NOW))
        self.assertEqual(self.supplicant.names(), ["Heimnetz", "Gastnetz"], "the old entry is gone")
        self.assertEqual(self.supplicant.current_name(), "Gastnetz")

    def test_a_hidden_network_is_asked_for_by_name(self) -> None:
        hidden = Network("Versteckt", "erfundenes-kennwort", hidden=True)
        self.supplicant.reach = {"Versteckt": hidden}
        self.connect("Versteckt", hidden.password)
        self.assertEqual(self.known(), [], "without scan_ssid it is not found")
        self.connect("Versteckt", hidden.password, hidden=True)
        self.assertEqual(self.secrets.wifi_networks(), [hidden.connected_at(NOW)])
        self.connect("Versteckt", None)
        self.assertEqual(self.supplicant.current_name(), "Versteckt")

    def test_names_and_passwords_with_unusual_characters(self) -> None:
        odd = Network('Café "Ecke" \\ 📷', 'pä"ss\\wört 🔑')
        self.supplicant.reach = {odd.ssid: odd, "Heimnetz": HOME}
        self.connect(odd.ssid, odd.password)
        self.assertEqual(self.secrets.wifi_networks(), [odd.connected_at(NOW)])
        self.connect("Heimnetz", HOME.password)
        self.connect(odd.ssid, None)
        self.assertEqual(self.supplicant.current_name(), odd.ssid)
        self.assertNotIn("ADD_NETWORK", self.supplicant.commands)

    def test_the_bound_of_sixteen(self) -> None:
        old = [Network(f"Netz {n}", HOME.password, last_connected=NOW - 100 - n) for n in range(16)]
        self.know(*old)
        self.supplicant.reach = {"Gastnetz": GUESTS}
        self.connect("Gastnetz", GUESTS.password)
        names = [ssid for ssid, _ in self.known()]
        self.assertEqual(len(names), MAX_KNOWN)
        self.assertEqual(names[0], "Gastnetz")
        self.assertNotIn("Netz 15", names, "the one connected longest ago dropped out")

    def test_a_newer_attempt_ends_the_older_one(self) -> None:
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        with mock.patch.object(wifi_attempt, "CONNECT_LIMIT_S", 10.0):
            self.wifi.connect("Gastnetz", "falsches-kennwort", None)
            wait_until(lambda: any(c.startswith("SELECT") for c in self.supplicant.commands))
            started = time.monotonic()
            self.connect("Heimnetz", HOME.password)
        self.assertLess(time.monotonic() - started, 8)
        self.assertEqual(self.known(), [("Heimnetz", NOW)])
        self.assertEqual(self.supplicant.names(), ["Heimnetz"])


class RestartTest(AttemptCase):
    """The service was stopped in the middle of an attempt. wpa_supplicant ran on."""

    def test_the_start_enables_every_network_again(self) -> None:
        self.know(Network("Heimnetz", "geheim-12345"), Network("Zweitnetz", "geheim-67890"))
        self.supplicant.reach = {"Zweitnetz": Network("Zweitnetz", "geheim-67890")}
        self.supplicant.entries[0].enabled = True
        self.supplicant.entries[1].enabled = False  # as the interrupted attempt left it
        self.wifi.restore_networks()
        self.assertTrue(self.finished(), self.supplicant.commands)
        enabled = [entry.enabled for entry in self.supplicant.entries.values()]
        self.assertEqual(
            (enabled, self.supplicant.commands), ([True, True], ["ENABLE_NETWORK all"])
        )

    def test_without_a_running_supplicant_nothing_is_asked(self) -> None:
        self.supplicant.close()
        Path("wpa/wlan0").unlink()
        with mock.patch.object(self.wifi, "command", return_value="") as command:
            self.wifi.restore_networks()
            time.sleep(0.2)
        self.assertEqual(command.call_count, 0)


class RefusedTest(AttemptCase):
    """What cannot be tried is refused before anything happens."""

    def test_refused(self) -> None:
        self.know(HOME)
        with self.assertRaises(UnknownNetworkError):
            self.wifi.connect("Gastnetz", None, None)
        for ssid, password, hidden in ((5, "x" * 8, None), ("Netz", 5, None), ("N", "", "ja")):
            with self.assertRaises(CredentialsError):
                self.wifi.connect(ssid, password, hidden)
        with self.assertRaises(CredentialsError) as caught:
            self.wifi.connect("Netz", "kurz", None)
        self.assertEqual(caught.exception.reason, "password")
        time.sleep(0.1)
        self.assertEqual(self.supplicant.commands, [], "nothing was tried")

    def test_without_an_interface_nothing_is_tried(self) -> None:
        with mock.patch.object(self.wifi, "interface", return_value=None):
            self.wifi.connect("Gastnetz", GUESTS.password, None)
            time.sleep(0.1)
        self.assertEqual((self.supplicant.commands, self.known()), ([], []))


class ForgetTest(AttemptCase):
    """Forgetting removes a network from the device and from wpa_supplicant."""

    def test_forgetting_the_current_network(self) -> None:
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        self.know(HOME.connected_at(NOW), GUESTS.connected_at(NOW - 10))
        self.assertEqual(self.supplicant.current_name(), "Heimnetz")
        self.wifi.forget("Heimnetz")
        self.assertEqual(self.known(), [("Gastnetz", NOW - 10)], "removed at once")
        self.assertTrue(self.finished())
        self.assertEqual(self.supplicant.names(), ["Gastnetz"])
        self.assertEqual(self.supplicant.current_name(), "Gastnetz", "the next known one")

    def test_forgetting_another_network_keeps_the_connection(self) -> None:
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": GUESTS}
        self.know(HOME.connected_at(NOW), GUESTS.connected_at(NOW - 10))
        self.wifi.forget("Gastnetz")
        self.assertTrue(self.finished())
        self.assertEqual(self.supplicant.names(), ["Heimnetz"])
        self.assertEqual(self.supplicant.current_name(), "Heimnetz")
        self.assertNotIn("SELECT_NETWORK 0", self.supplicant.commands)

    def test_forgetting_what_is_not_known(self) -> None:
        self.know(HOME)
        with self.assertRaises(UnknownNetworkError):
            self.wifi.forget("Gastnetz")
        with self.assertRaises(CredentialsError):
            self.wifi.forget(None)
        self.assertEqual(self.known(), [("Heimnetz", 0)])


class CardNetworkTest(AttemptCase):
    """The network of the card's Wi-Fi file becomes known once the frame is in it."""

    def setUp(self) -> None:
        super().setUp()
        Path("card").mkdir()
        Path("card/aludra-wifi.txt").write_text(
            f"ssid={GUESTS.ssid}\npassword={GUESTS.password}\n", encoding="utf-8"
        )

    def status(self) -> list[str]:
        _, lines = samples.printed(self.wifi.status)
        return lines

    def test_connected_to_the_card_network_it_is_remembered(self) -> None:
        self.supplicant.reach = {"Gastnetz": GUESTS}
        self.know(HOME.connected_at(NOW - 100))
        self.supplicant.load(GUESTS)  # as wifi_start offers it: after the known ones
        self.assertEqual(self.supplicant.current_name(), "Gastnetz")
        lines = self.status()
        self.assertEqual(self.secrets.wifi_networks()[0], GUESTS.connected_at(NOW))
        self.assertEqual(self.known(), [("Gastnetz", NOW), ("Heimnetz", NOW - 100)])
        self.assertIn("Wi-Fi: 'Gastnetz' of the card file is a known network now", lines)
        self.clock += 50
        self.assertEqual(self.status(), [], "remembered once")
        self.assertEqual(self.known()[0], ("Gastnetz", NOW))

    def test_a_card_network_that_never_connects_is_not_stored(self) -> None:
        other = Network("Gastnetz", "anderes-kennwort")
        self.supplicant.reach = {"Heimnetz": HOME, "Gastnetz": other}
        self.know(HOME.connected_at(NOW - 100))
        self.supplicant.load(GUESTS)
        self.assertEqual(self.supplicant.current_name(), "Heimnetz")
        self.status()
        self.assertEqual(self.known(), [("Heimnetz", NOW - 100)])
        self.supplicant.reach = {}
        self.supplicant.current = None
        self.status()
        self.assertEqual(self.known(), [("Heimnetz", NOW - 100)])

    def test_another_unknown_network_is_not_taken_for_the_card_network(self) -> None:
        Path("card/aludra-wifi.txt").write_text("ssid=Laden\n", encoding="utf-8")
        self.supplicant.reach = {"Gastnetz": GUESTS}
        self.supplicant.load(GUESTS)
        self.status()
        self.assertEqual(self.known(), [])

    def test_not_while_an_attempt_changes_wpa_supplicant(self) -> None:
        self.supplicant.reach = {"Gastnetz": GUESTS}
        self.supplicant.load(GUESTS)
        with mock.patch.object(self.wifi.attempts, "busy", return_value=True):
            self.status()
        self.assertEqual(self.known(), [])
        self.status()
        self.assertEqual(self.known(), [("Gastnetz", NOW)])

    def test_a_forgotten_card_network_is_not_remembered_again(self) -> None:
        self.supplicant.reach = {"Gastnetz": GUESTS}
        self.know(GUESTS.connected_at(NOW - 10))
        self.assertEqual(self.supplicant.current_name(), "Gastnetz")
        with mock.patch.object(wifi_attempt, "START_DELAY_S", 0.3):
            self.wifi.forget("Gastnetz")
            # wpa_supplicant is still in the network until the removal a moment later.
            self.assertEqual(self.status(), [])
            self.assertEqual(self.known(), [], "forgetting stands")
            self.assertTrue(self.finished())
        self.assertEqual(self.supplicant.names(), [])
        self.status()
        self.assertEqual(self.known(), [])

    def test_a_failed_write_is_reported_not_raised(self) -> None:
        self.supplicant.reach = {"Gastnetz": GUESTS}
        self.supplicant.load(GUESTS)
        moment = [100.0]
        self.wifi.monotonic = lambda: moment[0]
        full = OSError(28, "No space left on device")
        with mock.patch.object(self.secrets, "change_wifi_networks", side_effect=full) as change:
            lines = self.status()
            self.assertTrue(any("No space left" in line for line in lines), lines)
            self.status()
            self.assertEqual(change.call_count, 1, "not tried again at every reading")
            moment[0] += wifi.ADOPT_RETRY_S
            self.status()
            self.assertEqual(change.call_count, 2, "tried again a minute later")
        self.assertEqual(self.known(), [])
        moment[0] += wifi.ADOPT_RETRY_S
        self.status()
        self.assertEqual(self.known(), [("Gastnetz", NOW)], "remembered once it can be written")
