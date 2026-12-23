"""Addresses the user gives a plugin to fetch: only https on a name of the internet.

Every way of writing an address of this machine or of the home network is refused before the
address is stored, whatever the name then leads to (that is the broker's part,
test_own_hosts.py).
"""

from __future__ import annotations

import unittest

from service.frame_service.plugins import addresses
from service.frame_service.plugins.addresses import NOT_ALLOWED, NOT_HTTPS, UNUSABLE, AddressError


class Accepted(unittest.TestCase):
    """Addresses of feeds on the internet pass, in one stored form."""

    def test_usual_addresses_pass_unchanged(self) -> None:
        for address in (
            "https://www.example.org/feed.xml",
            "https://news.example.com/rss?section=world&lang=de",
            "https://example.co.uk/a/b/c.atom",
        ):
            self.assertEqual(addresses.checked(address), address)

    def test_the_stored_form(self) -> None:
        cases = {
            " https://Example.ORG/Feed ": "https://example.org/Feed",
            "HTTPS://example.org": "https://example.org/",
            "https://example.org:443/feed": "https://example.org/feed",
            "https://example.org./feed": "https://example.org/feed",
            "https://example.org/feed#top": "https://example.org/feed",
            "example.org/feed": "https://example.org/feed",
            "https://bücher.example/neu": "https://xn--bcher-kva.example/neu",
            "https://example.org/nachrichten/übersicht": "https://example.org/nachrichten/%C3%BCbersicht",
            "https://example.org/a%20b": "https://example.org/a%20b",
        }
        for given, stored in cases.items():
            self.assertEqual(addresses.checked(given), stored, given)

    def test_the_host_of_an_address(self) -> None:
        self.assertEqual(addresses.host_of("https://news.example.org/feed"), "news.example.org")
        given = ["https://a.example.org/1", "https://a.example.org/2", "http://b.example.org", 7]
        self.assertEqual(addresses.hosts_of(given), ("a.example.org",), "refused ones open nothing")


class Refused(unittest.TestCase):
    """Everything else is refused with the reason the surfaces name."""

    def assert_refused(self, reason: str, *given: object) -> None:
        for address in given:
            with self.assertRaises(AddressError, msg=repr(address)) as caught:
                addresses.checked(address)
            self.assertEqual(caught.exception.reason, reason, repr(address))

    def test_other_schemes(self) -> None:
        self.assert_refused(
            NOT_HTTPS,
            "http://example.org/feed",
            "ftp://example.org/feed",
            "file:///etc/passwd",
            "gopher://example.org",
            "javascript://example.org/%0aalert(1)",
            "hxxps://example.org",
        )

    def test_addresses_of_this_machine_in_every_notation(self) -> None:
        self.assert_refused(
            NOT_ALLOWED,
            "https://localhost/feed",
            "https://LOCALHOST./feed",
            "https://feed.localhost/",
            "https://127.0.0.1/",
            "https://127.1/",
            "https://2130706433/",  # decimal
            "https://017700000001/",  # octal
            "https://0177.0.0.1/",
            "https://0x7f000001/",  # hexadecimal
            "https://0x7f.0.0.1/",
            "https://1.2.3.0x4/",
            "https://[::1]/",
            "https://[0:0:0:0:0:0:0:1]/",
            "https://[::ffff:127.0.0.1]/",  # IPv4 in IPv6
            "https://[::ffff:7f00:1]/",
            "https://[64:ff9b::7f00:1]/",  # NAT64
            "https://[::1/",
            # full-width digits and stops, IDNA makes 127.0.0.1 of them
            "https://\uff11\uff12\uff17\uff0e\uff10\uff0e\uff10\uff0e\uff11/",
            "https://\u2460\u2461\u2466.0.0.1/",  # circled digits
        )

    def test_addresses_of_the_home_network(self) -> None:
        self.assert_refused(
            NOT_ALLOWED,
            "https://192.168.1.1/feed",
            "https://10.0.0.1/",
            "https://172.16.0.1/",
            "https://169.254.169.254/latest/meta-data/",  # link-local, cloud metadata
            "https://100.64.0.1/",
            "https://0.0.0.0/",
            "https://[fe80::1]/",
            "https://[fe80::1%25eth0]/",
            "https://[fd00::1]/",
            "https://router.local/",
            "https://nas.home.arpa/",
            "https://nas.lan/",
            "https://printer.internal",
            "https://fritz.box/",
            "https://wiki.intranet/",
            "https://1.168.192.in-addr.arpa/",
            "https://example.onion/",
            "https://router/",  # a single name: the search domains of the home network
        )

    def test_user_parts_ports_and_tricks(self) -> None:
        self.assert_refused(
            NOT_ALLOWED,
            "https://user@example.org/",
            "https://user:secret@example.org/",
            "https://example.org@127.0.0.1/",
            "https://example.org:443@10.0.0.1/",
            "https://example.org%40127.0.0.1/",
            "https://127.0.0.1#@example.org/",
            "https://127.0.0.1?@example.org/",
            "https://example.org\\@127.0.0.1/",
            "https://example.org:8443/",
            "https://example.org:80/",
            "https://example.org:0/",
            "https://example.org:99999/",
            "https://example.org:abc/",
            "https://exa mple.org/",
            "https://example.org/a b",
            "https://*.example.org/",
            "https://exa_mple.org/",
            "https:///example.org/",
            "https:/example.org/",
            "https://",
            "https://-.example.org/",
            "https://" + "a" * 64 + ".example.org/",
        )

    def test_unusable_values(self) -> None:
        self.assert_refused(
            UNUSABLE,
            "",
            "   ",
            None,
            42,
            ["https://example.org"],
            "https://example.org/\x00",
            "https://example.org/a\nb",
            "https://example.org/\u200b",
            "https://example.org/" + "a" * 500,
        )

    def test_what_is_stored_can_be_read_again(self) -> None:
        """The form that is stored may be longer than what was typed, and counts."""
        longest = addresses.checked("example.org/" + "a" * 480)
        self.assertEqual((len(longest), addresses.checked(longest)), (500, longest))
        self.assert_refused(UNUSABLE, "example.org/" + "a" * 481, "example.org/" + "ä" * 100)


if __name__ == "__main__":
    unittest.main()
