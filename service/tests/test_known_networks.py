"""The list of known Wi-Fi networks: what is accepted, the order, the bound, the key."""

from __future__ import annotations

import unittest

from service.frame_service import known_networks
from service.frame_service.known_networks import MAX_KNOWN, CredentialsError, Network

# The example of IEEE 802.11i (H.4.1): the key every implementation has to derive.
STANDARD = Network("IEEE", "password")
STANDARD_KEY = "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e"
PASSWORD = "erfundenes-kennwort"  # noqa: S105 - invented


def numbered(count: int, start: int = 1000) -> list[Network]:
    """Return `count` networks, the first connected most recently."""
    return [Network(f"Netz {n}", PASSWORD, last_connected=start - n) for n in range(count)]


class CheckedTest(unittest.TestCase):
    """Only credentials wpa_supplicant can use become a network."""

    def refused(self, ssid: str, password: str) -> str:
        with self.assertRaises(CredentialsError) as caught:
            known_networks.checked(ssid, password)
        return caught.exception.reason

    def test_accepted(self) -> None:
        cases = {
            ("Heimnetz 5G", "geheim 12=3"): Network("Heimnetz 5G", "geheim 12=3"),
            ("  Netz mit Rand ", ""): Network("  Netz mit Rand ", ""),
            ("Offen", ""): Network("Offen"),
            ("x" * 32, "12345678"): Network("x" * 32, "12345678"),
            ("ü" * 16, "x" * 63): Network("ü" * 16, "x" * 63),
            ('Café "\\" 📷', 'pä"ss\\wört 🔑'): Network('Café "\\" 📷', 'pä"ss\\wört 🔑'),
        }
        for (ssid, password), expected in cases.items():
            self.assertEqual(known_networks.checked(ssid, password), expected, ssid)
        hidden = known_networks.checked("Versteckt", PASSWORD, hidden=True)
        self.assertEqual(hidden, Network("Versteckt", PASSWORD, hidden=True))

    def test_control_characters_are_refused(self) -> None:
        for name, password in (("Netz\rssid=x", "geheim123"), ("Netz", "geheim\x0b123")):
            self.assertEqual(self.refused(name, password), "network", (name, password))
        for character in ("\n", "\x00", "\x1b", "\x7f", "\x85", "\u2028"):
            self.assertEqual(self.refused(f"Ne{character}tz", "geheim123"), "network")
            self.assertEqual(self.refused("Netz", f"geheim{character}123"), "network")

    def test_lengths(self) -> None:
        self.assertEqual(self.refused("", "geheim123"), "network")
        self.assertEqual(self.refused("   ", "geheim123"), "network")
        self.assertEqual(self.refused("x" * 33, "geheim123"), "network")
        self.assertEqual(self.refused("ü" * 17, "geheim123"), "network", "34 bytes")
        self.assertEqual(self.refused("Netz", "1234567"), "password")
        self.assertEqual(self.refused("Netz", "x" * 64), "password")
        self.assertEqual(self.refused("Netz", "ü" * 32), "password", "64 bytes")

    def test_usable(self) -> None:
        self.assertTrue(known_networks.usable(Network("Netz", PASSWORD)))
        self.assertTrue(known_networks.usable(Network("Offen")))
        for password in ("kurz", "x" * 64, "mit\x07klingel"):
            self.assertFalse(known_networks.usable(Network("Netz", password)), password)


class ListTest(unittest.TestCase):
    """Most recently connected first, each name once, at most sixteen."""

    def test_a_connection_puts_the_network_first(self) -> None:
        known = numbered(3)
        back = known[2].connected_at(2000)
        self.assertEqual(
            [n.ssid for n in known_networks.remembered(known, back)], ["Netz 2", "Netz 0", "Netz 1"]
        )
        new = Network("Neu", PASSWORD, last_connected=2000)
        self.assertEqual(known_networks.remembered(known, new), [new, *known])

    def test_a_new_password_replaces_the_old_one(self) -> None:
        known = numbered(2)
        changed = Network("Netz 1", "neues-kennwort", last_connected=5000)
        self.assertEqual(known_networks.remembered(known, changed), [changed, known[0]])

    def test_the_bound_drops_the_least_recently_connected(self) -> None:
        known = numbered(MAX_KNOWN)
        new = Network("Neu", PASSWORD, last_connected=2000)
        after = known_networks.remembered(known, new)
        self.assertEqual(len(after), MAX_KNOWN)
        self.assertEqual(after, [new, *known[:-1]], "Netz 15 dropped out")

    def test_a_network_never_connected_yet_is_kept_when_it_is_added(self) -> None:
        known = numbered(MAX_KNOWN)
        from_card = Network("Von der Karte", PASSWORD)
        after = known_networks.remembered(known, from_card)
        self.assertEqual(after, [*known[:-1], from_card])

    def test_a_document_with_too_many_is_cut(self) -> None:
        document = known_networks.to_document(numbered(MAX_KNOWN + 4))
        self.assertEqual(known_networks.from_document(document), numbered(MAX_KNOWN))

    def test_document_order(self) -> None:
        mixed = [Network("Alt", last_connected=5), Network("Nie"), Network("Neu", last_connected=9)]
        found = known_networks.from_document(known_networks.to_document(mixed))
        self.assertEqual([n.ssid for n in found], ["Neu", "Alt", "Nie"])

    def test_forgotten_and_find(self) -> None:
        known = numbered(3)
        self.assertEqual(known_networks.forgotten(known, "Netz 1"), [known[0], known[2]])
        self.assertEqual(known_networks.forgotten(known, "Fremd"), known)
        self.assertEqual(known_networks.find(known, "Netz 2"), known[2])
        self.assertIsNone(known_networks.find(known, "netz 2"))

    def test_priorities(self) -> None:
        priority = known_networks.priorities(numbered(3))
        self.assertEqual(priority, {"Netz 0": 3, "Netz 1": 2, "Netz 2": 1})


class KeyTest(unittest.TestCase):
    """The key is the one of the standard. wpa_supplicant never gets the password."""

    def test_the_key_of_the_standard(self) -> None:
        self.assertEqual(known_networks.key(STANDARD), STANDARD_KEY)

    def test_the_name_is_part_of_the_key(self) -> None:
        same_password = {known_networks.key(Network(name, PASSWORD)) for name in ("A", "B", "Ä")}
        self.assertEqual(len(same_password), 3)
