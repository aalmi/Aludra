"""The pairing link without a running service: one token, five minutes, one phone."""

from __future__ import annotations

import unittest
from unittest import mock

from frame_kit import qr

from service.frame_service.api_v2 import pairing_routes
from service.frame_service.pairing.codes import ACCEPTED, NO_ROOM
from service.frame_service.pairing.links import (
    LINK_LIFETIME_S,
    NO_LINK,
    TOKEN_BYTES,
    PairingLinks,
)
from service.tests import qr_reading


class Clock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class LinksTest(unittest.TestCase):
    """The link: a random token, valid five minutes, for one phone, until the view is left."""

    def setUp(self) -> None:
        self.clock = Clock()
        self.changes = 0
        self.links = PairingLinks(self.count, self.clock)

    def count(self) -> None:
        self.changes += 1

    def test_no_link_before_one_is_opened(self) -> None:
        self.assertFalse(self.links.is_open())
        self.assertEqual(self.links.redeem("A" * 24), NO_LINK)
        self.assertEqual(self.links.redeem(""), NO_LINK, "nor does an empty token fit none")
        self.assertEqual(self.changes, 0)

    def test_a_token_has_at_least_128_bits_and_only_letters_of_an_address(self) -> None:
        self.assertGreaterEqual(TOKEN_BYTES * 8, 128)
        tokens = {self.links.open().token for _ in range(50)}
        self.assertEqual(len(tokens), 50, "each one is new")
        for token in tokens:
            self.assertRegex(token, r"^[A-Za-z0-9_-]{24}$")
            self.assertIsNotNone(pairing_routes.TOKEN_FORM.fullmatch(token))

    def test_the_right_token_works_once(self) -> None:
        opened = self.links.open()
        self.assertEqual(opened.remaining_ms, LINK_LIFETIME_S * 1000)
        self.assertTrue(self.links.is_open())
        self.assertEqual(self.changes, 1)
        self.assertEqual(self.links.redeem(opened.token), ACCEPTED)
        self.assertFalse(self.links.is_open(), "the screen closes its code")
        self.assertEqual(self.changes, 2)
        self.assertEqual(self.links.redeem(opened.token), NO_LINK, "a second phone needs its own")
        self.assertEqual(self.changes, 2)

    def test_a_wrong_token_changes_nothing_however_often(self) -> None:
        opened = self.links.open()
        other = ("B" if opened.token[0] == "A" else "A") + opened.token[1:]
        for wrong in (other, opened.token[:-1], opened.token + "A", "é" * 24):
            for _ in range(20):
                self.assertEqual(self.links.redeem(wrong), NO_LINK, wrong)
        self.assertTrue(self.links.is_open())
        self.assertEqual(self.links.redeem(opened.token), ACCEPTED, "tries are not counted")

    def test_tokens_are_compared_in_constant_time(self) -> None:
        opened = self.links.open()
        with mock.patch("hmac.compare_digest", return_value=False) as compare:
            self.assertEqual(self.links.redeem(opened.token), NO_LINK)
        compare.assert_called_once_with(opened.token.encode(), opened.token.encode())

    def test_a_new_link_never_reports_more_than_its_lifetime(self) -> None:
        for now in (4194080.523953197, 1048569.2025532842, 1000.0):
            self.clock.now = now
            self.assertEqual(self.links.open().remaining_ms, LINK_LIFETIME_S * 1000, now)

    def test_the_link_ends_after_five_minutes(self) -> None:
        opened = self.links.open()
        self.clock.now += LINK_LIFETIME_S - 0.001
        self.assertTrue(self.links.is_open())
        self.clock.now += 0.001
        self.assertFalse(self.links.is_open())
        self.assertEqual(self.links.redeem(opened.token), NO_LINK)

    def test_a_new_link_ends_the_one_before(self) -> None:
        first = self.links.open()
        self.clock.now += 100
        second = self.links.open()
        self.assertEqual(second.remaining_ms, LINK_LIFETIME_S * 1000, "counted anew")
        self.assertEqual(self.links.redeem(first.token), NO_LINK)
        self.assertEqual(self.links.redeem(second.token), ACCEPTED)

    def test_closing_ends_the_link_at_once(self) -> None:
        opened = self.links.open()
        self.links.close(opened.token)
        self.assertFalse(self.links.is_open())
        self.assertEqual(self.changes, 2)
        self.assertEqual(self.links.redeem(opened.token), NO_LINK)
        self.links.close(opened.token)
        self.links.close()
        self.assertEqual(self.changes, 2, "nothing was open any more")

    def test_a_late_goodbye_of_an_older_view_leaves_the_new_link(self) -> None:
        first = self.links.open()
        second = self.links.open()
        self.links.close(first.token)
        self.assertTrue(self.links.is_open())
        self.assertEqual(self.links.redeem(second.token), ACCEPTED)

    def test_without_room_the_link_stays_until_a_device_was_forgotten(self) -> None:
        opened = self.links.open()
        self.assertEqual(self.links.redeem(opened.token, lambda: False), NO_ROOM)
        self.assertTrue(self.links.is_open())
        self.assertEqual(self.changes, 1)
        room = mock.Mock(return_value=False)
        self.assertEqual(self.links.redeem("A" * 24, room), NO_LINK)
        room.assert_not_called()  # a wrong token does not learn whether there is room
        self.assertEqual(self.links.redeem(opened.token, lambda: True), ACCEPTED)


class AddressTest(unittest.TestCase):
    """What the QR code says: the address of the frame, the token behind the `#`."""

    def test_the_token_stands_in_the_part_no_browser_sends(self) -> None:
        url = pairing_routes.link_url("192.168.0.42", 80, "abc-DEF_123")
        self.assertEqual(url, "http://192.168.0.42/#pair=abc-DEF_123")
        self.assertEqual(
            pairing_routes.link_url("10.0.0.7", 8080, "t"), "http://10.0.0.7:8080/#pair=t"
        )

    def test_the_longest_address_fits_a_code_a_camera_reads_from_the_screen(self) -> None:
        links = PairingLinks()
        url = pairing_routes.link_url("255.255.255.255", 65535, links.open().token)
        code = qr.encode(url.encode("ascii"))
        self.assertLessEqual(code.version, 4, "33 modules a side at most")
        self.assertEqual(qr_reading.read(code.rows).content.decode("ascii"), url)

    def own_address(self, found: str, test: bool = False) -> str:
        app = mock.Mock()
        app.status.get.return_value.address = found
        app.paths.test = test
        return pairing_routes.own_address(app)

    def test_only_an_address_a_phone_can_open_counts(self) -> None:
        self.assertEqual(self.own_address("192.168.0.42"), "192.168.0.42")
        for none in ("", "fe80::1", "2001:db8::7", "aludra", "192.168.0"):
            self.assertEqual(self.own_address(none), "", none)

    def test_a_test_service_without_a_network_names_this_machine(self) -> None:
        self.assertEqual(self.own_address("", test=True), "127.0.0.1")
        self.assertEqual(self.own_address("10.1.2.3", test=True), "10.1.2.3")
