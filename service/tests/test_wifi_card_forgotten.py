"""Forgotten stays forgotten: the network of the card's Wi-Fi file, once forgotten on the device.

Neither the start of the Wi-Fi (`wifi_start`) nor the reading of the state
(`Wifi._adopt_card_network`) take that network from the file again, also after a restart,
until the file names something else. The mark of the file stands in `secrets.json`, without
the password.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from unittest import mock

from service.frame_service import card_files
from service.frame_service.known_networks import Network
from service.frame_service.paths import Paths
from service.frame_service.secret_store import CARD_FORGOTTEN
from service.frame_service.system import wifi_start
from service.frame_service.system.wifi import Wifi
from service.tests import system_samples as samples
from service.tests.test_wifi_attempt import GUESTS, HOME, NOW, AttemptCase

CARD_FILE = Path("card/aludra-wifi.txt")
SECRETS = Path("data/configuration/secrets.json")


class CardForgottenTest(AttemptCase):
    """The frame is in the network of the card file and knows it. Then it is forgotten."""

    def setUp(self) -> None:
        super().setUp()
        Path("card").mkdir()
        self.card_names(GUESTS)
        self.supplicant.reach = {"Gastnetz": GUESTS, "Heimnetz": HOME}
        self.know(GUESTS.connected_at(NOW), HOME.connected_at(NOW - 10))

    def card_names(self, network: Network) -> None:
        CARD_FILE.write_text(
            f"ssid={network.ssid}\npassword={network.password}\n", encoding="utf-8"
        )

    def forget(self, ssid: str) -> None:
        self.wifi.forget(ssid)
        self.assertTrue(self.finished())

    def restarted(self, offered: Network = GUESTS) -> Wifi:
        """Return the Wi-Fi of a service started again. wpa_supplicant offers the card network."""
        self.secrets = samples.secret_store(Path())
        self.wifi = Wifi(Path("wpa"), Path("run"), Path("card"), self.secrets, test=False)
        self.wifi.attempts.clock = lambda: self.clock
        patch = mock.patch.object(self.wifi, "interface", return_value="wlan0")
        patch.start()
        self.addCleanup(patch.stop)
        # wpa_supplicant as an older start configured it: with the card network.
        self.supplicant.entries.clear()
        self.supplicant.current = None
        self.supplicant.load(*self.secrets.wifi_networks(), offered)
        return self.wifi

    def offered_at_start(self) -> list[str]:
        """Return the names wifi_start would give wpa_supplicant now."""
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.root)}):
            return [network.ssid for network in wifi_start.networks(Paths.from_environment())]

    def test_the_mark_is_kept_without_the_password(self) -> None:
        self.forget("Gastnetz")
        text = SECRETS.read_text(encoding="utf-8")
        mark = json.loads(text)[CARD_FORGOTTEN]
        self.assertEqual(mark, card_files.wifi_mark(GUESTS))
        self.assertNotIn(GUESTS.password, text, "the password went with the network")
        self.assertEqual(stat.S_IMODE(SECRETS.stat().st_mode), 0o600)

    def test_after_a_restart_it_is_neither_offered_nor_remembered(self) -> None:
        self.forget("Gastnetz")
        self.assertEqual(self.offered_at_start(), ["Heimnetz"])
        self.supplicant.reach = {"Gastnetz": GUESTS}
        self.restarted()
        self.assertEqual(self.supplicant.current_name(), "Gastnetz")
        samples.printed(self.wifi.status)
        self.assertEqual(self.known(), [("Heimnetz", NOW - 10)], "forgotten stays forgotten")

    def test_a_changed_file_is_taken_again(self) -> None:
        self.forget("Gastnetz")
        changed = Network("Gastnetz", "winter-2026")
        self.card_names(changed)
        self.assertEqual(self.offered_at_start(), ["Heimnetz", "Gastnetz"])
        self.supplicant.reach = {"Gastnetz": changed}
        self.restarted(changed)
        samples.printed(self.wifi.status)
        self.assertEqual(self.known()[0], ("Gastnetz", NOW))

    def test_forgetting_another_network_sets_no_mark(self) -> None:
        self.forget("Heimnetz")
        self.assertNotIn(CARD_FORGOTTEN, json.loads(SECRETS.read_text(encoding="utf-8")))
        self.assertEqual(self.offered_at_start(), ["Gastnetz"])

    def test_without_a_card_file_nothing_is_marked(self) -> None:
        CARD_FILE.unlink()
        self.forget("Gastnetz")
        self.assertNotIn(CARD_FORGOTTEN, json.loads(SECRETS.read_text(encoding="utf-8")))
