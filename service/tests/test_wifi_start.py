"""The starter of the Wi-Fi: the configuration of wpa_supplicant from the known networks."""

from __future__ import annotations

import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service.known_networks import Network
from service.frame_service.paths import Paths
from service.frame_service.system import wifi_start
from tests.lib.temp import temp_dir

# The example of IEEE 802.11i (H.4.1): the key every implementation has to derive.
STANDARD_KEY = "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e"
LONG_ENOUGH = "erfundenes-kennwort"
BASIC_LINES = 2


class WifiStartCase(unittest.TestCase):
    """A device in a temporary directory with one Wi-Fi interface."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        for name in ("data/configuration", "run", "card", "sys/wlan0/wireless"):
            (self.root / name).mkdir(parents=True)
        patches = (
            mock.patch.dict(
                os.environ, {"ALUDRA_TEST": str(self.root), "ALUDRA_WPA": "/run/sockets"}
            ),
            mock.patch.object(wifi_start, "INTERFACES", self.root / "sys"),
            mock.patch.object(wifi_start, "_quietly", self.note_helper),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.paths = Paths.from_environment()
        self.helpers: list[tuple[str, ...]] = []
        self.started: list[list[str]] = []

    def note_helper(self, *command: str) -> None:
        self.helpers.append(command)

    def store(self, ssid: str, password: str, **more: object) -> None:
        self.store_all({"ssid": ssid, "password": password, **more})

    def store_all(self, *networks: dict[str, object]) -> None:
        secrets = {"wifi": list(networks), "plugins": {}}
        (self.root / "data/configuration/secrets.json").write_text(
            json.dumps(secrets), encoding="utf-8"
        )

    def start(self) -> tuple[str, str]:
        """Run the starter. Return what it reported and the configuration it wrote."""
        with contextlib.redirect_stdout(io.StringIO()) as output:
            status = wifi_start.main(lambda _program, arguments: self.started.append(arguments))
        self.assertEqual(status, 1, "only wpa_supplicant taking over ends the starter")
        return output.getvalue(), (self.root / "run/wpa.conf").read_text()


class ConfigurationTest(WifiStartCase):
    """What wpa_supplicant is given, whatever is stored."""

    def test_the_key_is_the_one_of_the_standard(self) -> None:
        block = wifi_start.network_block(Network("IEEE", "password"), 3)
        expected = f"network={{\n\tssid=49454545\n\tpsk={STANDARD_KEY}\n\tpriority=3\n}}\n"
        self.assertEqual(block, expected)

    def test_stored_network(self) -> None:
        self.store("Heimnetz", LONG_ENOUGH)
        _, configuration = self.start()
        lines = configuration.splitlines()
        self.assertEqual(lines[:2], ["ctrl_interface=/run/sockets", "country=DE"])
        self.assertIn(f"\tssid={b'Heimnetz'.hex()}", lines)
        self.assertNotIn(LONG_ENOUGH, configuration, "only the derived key, never the password")
        self.assertRegex(configuration, r"\tpsk=[0-9a-f]{64}\n")
        program = ["wpa_supplicant", "-i", "wlan0", "-c", str(self.root / "run/wpa.conf")]
        self.assertIn("\tpriority=1", lines)
        self.assertNotIn("\tscan_ssid=1", lines)
        self.assertEqual(self.started, [program])
        self.assertIn(("rfkill", "unblock", "wifi"), self.helpers)
        self.assertIn(("ip", "link", "set", "wlan0", "up"), self.helpers)

    def test_the_configuration_is_for_root_only_and_no_temporary_file_is_left(self) -> None:
        self.store("Heimnetz", LONG_ENOUGH)
        self.start()
        run = self.root / "run"
        self.assertEqual([path.name for path in run.iterdir()], ["wpa.conf"])
        self.assertEqual((run / "wpa.conf").stat().st_mode & 0o777, 0o600)

    def test_a_password_that_cannot_be_one_does_not_block_the_start(self) -> None:
        for password in ("kurz", "x" * 64, "mit\x07klingel"):
            self.store("Heimnetz", password)
            self.started.clear()
            output, configuration = self.start()
            self.assertEqual(len(configuration.splitlines()), BASIC_LINES, password)
            self.assertIn("cannot be a Wi-Fi password", output)
            self.assertNotIn(password, output)
            self.assertEqual(len(self.started), 1, "wpa_supplicant starts all the same")

    def test_open_network(self) -> None:
        self.store('Offenes "Netz"', "")
        _, configuration = self.start()
        name = b'Offenes "Netz"'.hex()
        expected = f"network={{\n\tssid={name}\n\tkey_mgmt=NONE\n\tpriority=1\n}}\n"
        self.assertTrue(configuration.endswith(expected))

    def test_without_credentials_it_starts_so_that_networks_can_be_searched(self) -> None:
        single = '{"wifi": {"ssid": "Heimnetz", "password": "erfundenes-kennwort"}}'
        for content in (None, "{}", "[1", '{"wifi": [{"ssid": 5}]}', single):
            if content is not None:
                (self.root / "data/configuration/secrets.json").write_text(content)
            self.started.clear()
            _, configuration = self.start()
            self.assertEqual(len(configuration.splitlines()), BASIC_LINES, content)
            self.assertEqual(len(self.started), 1)

    def test_every_known_network_most_recent_first(self) -> None:
        self.store_all(
            {"ssid": "Alt", "password": LONG_ENOUGH, "last_connected": 100},
            {"ssid": "Neu", "password": "", "last_connected": 300},
            {"ssid": "Versteckt", "password": LONG_ENOUGH, "hidden": True, "last_connected": 200},
            {"ssid": "Nie", "password": LONG_ENOUGH},
        )
        _, configuration = self.start()
        blocks = configuration.split("network=")[1:]
        names = [bytes.fromhex(block.split("ssid=")[1].split()[0]).decode() for block in blocks]
        self.assertEqual(names, ["Neu", "Versteckt", "Alt", "Nie"])
        priorities = [block.split("priority=")[1].split()[0] for block in blocks]
        self.assertEqual(priorities, ["4", "3", "2", "1"])
        self.assertEqual(["scan_ssid=1" in block for block in blocks], [False, True, False, False])
        self.assertIn("key_mgmt=NONE", blocks[0])

    def test_unusual_characters_cannot_break_the_file(self) -> None:
        names = ['Ein "Netz"', "back\\slash", "Küche", "Kamera 📷", "a}\n network={"[:16]]
        passwords = ['quo"te"s-12', "back\\slash\\", "pässwört-ü", "emoji-🔑-key", "x=y}{#;'"]
        self.store_all(
            *(
                {"ssid": n, "password": p, "last_connected": 10 - i}
                for i, (n, p) in enumerate(zip(names, passwords))
            )
        )
        output, configuration = self.start()
        self.assertIn("'a}", output, "the name with a line break is left out")
        blocks = configuration.split("network=")[1:]
        self.assertEqual(len(blocks), 4)
        for block, name, password in zip(blocks, names, passwords):
            self.assertIn(f"\tssid={name.encode().hex()}\n", block)
            self.assertNotIn(password, configuration)
        for line in configuration.splitlines():
            self.assertRegex(
                line, r"^(ctrl_interface=|country=|network=\{|\t\w+=[0-9a-fA-FNOE]+|\})"
            )

    def test_a_password_that_cannot_be_one_leaves_out_that_network_only(self) -> None:
        self.store_all(
            {"ssid": "Heimnetz", "password": "kurz", "last_connected": 9},
            {"ssid": "Gastnetz", "password": LONG_ENOUGH},
        )
        output, configuration = self.start()
        self.assertIn("'Heimnetz' cannot be a Wi-Fi password", output)
        self.assertNotIn(b"Heimnetz".hex(), configuration)
        self.assertIn(b"Gastnetz".hex(), configuration)

    def test_the_country_of_the_frame(self) -> None:
        settings = {"core": {"country": "AT"}}
        (self.root / "data/configuration/settings.json").write_text(
            json.dumps(settings), encoding="utf-8"
        )
        self.assertIn("country=AT\n", self.start()[1])


class CardFileTest(WifiStartCase):
    """A device without stored credentials takes those of the file on the card."""

    def card_file(self, name: str, text: str) -> Path:
        path = self.root / "card" / name
        path.write_bytes(text.encode())
        return path

    def test_the_file_on_the_card(self) -> None:
        self.card_file(
            "aludra-wifi.txt", f"﻿# Zugang\r\n ssid = Gastnetz \r\npassword={LONG_ENOUGH}\r\n"
        )
        _, configuration = self.start()
        self.assertIn(f"ssid={b'Gastnetz'.hex()}", configuration)
        self.assertEqual(configuration, self.expected("Gastnetz", LONG_ENOUGH))

    def expected(self, ssid: str, password: str) -> str:
        block = wifi_start.network_block(Network(ssid, password), 1)
        return "ctrl_interface=/run/sockets\ncountry=DE\n" + block

    def test_the_file_of_the_first_version_is_still_read(self) -> None:
        self.card_file("wlan.txt", f"ssid=Altnetz\npasswort={LONG_ENOUGH}\n")
        self.assertEqual(self.start()[1], self.expected("Altnetz", LONG_ENOUGH))
        self.card_file("aludra-wifi.txt", f"ssid=Neunetz\npassword={LONG_ENOUGH}\n")
        self.assertEqual(
            self.start()[1], self.expected("Neunetz", LONG_ENOUGH), "the new name first"
        )

    def test_with_both_files_the_old_one_counts_if_the_new_one_names_no_network(self) -> None:
        self.card_file("wlan.txt", f"ssid=Altnetz\npasswort={LONG_ENOUGH}\n")
        for nameless in ("", "# nur ein Kommentar\n", f"password={LONG_ENOUGH}\n", "ssid=\n"):
            self.card_file("aludra-wifi.txt", nameless)
            self.assertEqual(self.start()[1], self.expected("Altnetz", LONG_ENOUGH), nameless)

    def test_a_card_network_the_device_does_not_know_comes_last(self) -> None:
        self.card_file("aludra-wifi.txt", f"ssid=Gastnetz\npassword={LONG_ENOUGH}\n")
        self.store("Heimnetz", LONG_ENOUGH, last_connected=5)
        expected = (
            "ctrl_interface=/run/sockets\ncountry=DE\n"
            + wifi_start.network_block(Network("Heimnetz", LONG_ENOUGH), 2)
            + wifi_start.network_block(Network("Gastnetz", LONG_ENOUGH), 1)
        )
        self.assertEqual(self.start()[1], expected)

    def test_a_card_network_the_device_knows_is_not_given_twice(self) -> None:
        self.card_file("aludra-wifi.txt", "ssid=Heimnetz\npassword=anderes-kennwort\n")
        self.store("Heimnetz", LONG_ENOUGH)
        self.assertEqual(self.start()[1], self.expected("Heimnetz", LONG_ENOUGH), "the stored one")

    def test_hidden_network_on_the_card(self) -> None:
        self.card_file("aludra-wifi.txt", f"ssid=Versteckt\npassword={LONG_ENOUGH}\nhidden=ja\n")
        self.assertIn("\tscan_ssid=1\n", self.start()[1])


class InterfaceTest(WifiStartCase):
    """The interface may appear late, or never."""

    def test_waits_for_the_interface(self) -> None:
        wireless = self.root / "sys/wlan0/wireless"
        wireless.rmdir()
        waits: list[float] = []

        def sleep(seconds: float) -> None:
            waits.append(seconds)
            if len(waits) == 3:
                wireless.mkdir()

        self.assertEqual(wifi_start.interface(30, sleep), "wlan0")
        self.assertEqual(waits, [1, 1, 1])

    def test_without_an_interface_nothing_is_started(self) -> None:
        (self.root / "sys/wlan0/wireless").rmdir()
        quick = mock.patch.object(wifi_start, "WAIT_S", 0)
        with quick, contextlib.redirect_stdout(io.StringIO()) as output:
            status = wifi_start.main(lambda _program, arguments: self.started.append(arguments))
        self.assertEqual((status, self.started), (0, []))
        self.assertIn("no interface found", output.getvalue())
        self.assertFalse((self.root / "run/wpa.conf").exists())
