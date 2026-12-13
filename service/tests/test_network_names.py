"""A Wi-Fi name that is no UTF-8 is listed as printed and still reached by its real bytes."""

from __future__ import annotations

import hashlib
import unittest

from service.frame_service import known_networks
from service.frame_service.known_networks import CredentialsError, Network
from service.frame_service.network_names import decoded_ssid, ssid_bytes
from service.frame_service.system import wifi_start
from service.frame_service.system.supplicant import Supplicant

# "Café" as an older router sends it (Latin-1), and as wpa_supplicant prints that.
LATIN_1 = b"Caf\xe9"
PRINTED = "Caf\\xe9"
PASSWORD = "long enough"  # noqa: S105 - invented


class NameBytesTest(unittest.TestCase):
    """`ssid_bytes` is the way back from what `decoded_ssid` shows."""

    def test_a_name_that_is_no_utf_8_is_shown_as_printed_and_means_its_bytes(self) -> None:
        self.assertEqual(decoded_ssid(PRINTED), PRINTED)
        self.assertEqual(ssid_bytes(PRINTED), LATIN_1)
        self.assertEqual(ssid_bytes('A\\xff\\"B\\\\'), b'A\xff"B\\')

    def test_every_other_name_is_its_text(self) -> None:
        names = ("Heimnetz", "Café 📷", "C:\\new", "a\\b", "\\x4", "a\\xzz", "100\\x25")
        for name in names:
            self.assertEqual(ssid_bytes(name), name.encode(), name)
        # A text that looks printed but would be UTF-8 was decoded by `decoded_ssid` already:
        # shown like this, it is the real name of a network.
        self.assertEqual(ssid_bytes("Caf\\xc3\\xa9"), b"Caf\\xc3\\xa9")

    def test_the_way_there_and_back_for_every_single_byte(self) -> None:
        for value in range(0x80, 0x100):
            printed = f"a\\x{value:02x}"
            self.assertEqual(ssid_bytes(decoded_ssid(printed)), bytes([0x61, value]), printed)


class GivenToTheSupplicantTest(unittest.TestCase):
    """The running wpa_supplicant and its configuration get the bytes, the key is made of them."""

    def test_the_running_supplicant_gets_the_bytes(self) -> None:
        asked: list[str] = []

        def ask(command: str) -> str:
            asked.append(command)
            return "7" if command == "ADD_NETWORK" else "OK"

        Supplicant(ask).add(Network(PRINTED, PASSWORD), 1)
        self.assertIn(f"SET_NETWORK 7 ssid {LATIN_1.hex()}", asked)
        key = hashlib.pbkdf2_hmac("sha1", PASSWORD.encode(), LATIN_1, 4096, 32).hex()
        self.assertIn(f"SET_NETWORK 7 psk {key}", asked)

    def test_the_configuration_at_start_gets_the_bytes(self) -> None:
        block = wifi_start.network_block(Network(PRINTED, PASSWORD), 1)
        self.assertIn(f"\tssid={LATIN_1.hex()}\n", block)
        self.assertIn(f"\tpsk={known_networks.key(Network(PRINTED, PASSWORD))}\n", block)

    def test_the_length_is_that_of_the_bytes(self) -> None:
        longest = "\\xe9" * known_networks.SSID_MAX_BYTES  # 32 bytes, 128 characters as text
        self.assertEqual(known_networks.checked(longest, PASSWORD).ssid, longest)
        with self.assertRaises(CredentialsError):
            known_networks.checked(longest + "\\xe9", PASSWORD)
