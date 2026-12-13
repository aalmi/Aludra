"""Hosts the user named (`own_hosts`): reachable for one run, on port 443, and only on the internet.

The user enters an address of a feed, the service lets the data part of that plugin reach its
host. Whatever the name leads to is checked by the broker at every connection, and it connects
to the very address it checked. None of this widens what other hosts or plugins get.
"""

from __future__ import annotations

import socket
import time
import unittest
from typing import Any
from unittest import mock

from frame_runner import wire
from frame_runner.guard import NetworkGuard

from service.frame_service.plugins import values
from service.frame_service.plugins.broker import Broker
from service.tests.plugin_support import parsed

OWN = "feed.example.org"
PUBLIC = "93.184.215.14"
DENIED = {"ok": False, "denied": True}
# Ways a name of the internet can lead into the home network, this machine or nowhere useful.
# Nothing is bound to any of them, they are what a name may lead to.
INSIDE_V4 = (
    "127.0.0.1", "127.8.9.10", "10.1.2.3", "172.16.5.4", "172.31.255.255", "192.168.178.1",
    "169.254.169.254", "100.64.0.1", "0.0.0.0",  # noqa: S104
    "192.0.0.8", "198.18.0.1", "224.0.0.251",
    "255.255.255.255",
)  # fmt: skip
INSIDE_V6 = (
    "::1", "::", "fe80::1", "fd00::1", "fc00::5", "ff02::fb", "::ffff:192.168.1.1",
    "::ffff:127.0.0.1", "::ffff:0:10.0.0.1", "64:ff9b::a00:1", "64:ff9b::7f00:1",
    "64:ff9b:1::a00:1", "2002:c0a8:101::1", "::c0a8:101", "2001:db8::1", "fec0::1",
)  # fmt: skip


def answer_of(address: str) -> list[Any]:
    """Return what getaddrinfo gives for a name that leads to this address."""
    if ":" in address:
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (address, 443, 0, 0))]
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))]


class Asking(unittest.TestCase):
    """Sends one request to a broker as the guard of a data part would."""

    def ask(self, broker: Broker, **request: Any) -> dict[str, Any]:
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        wire.send(theirs, {"host": OWN, "port": 443, "family": socket.AF_INET, **request})
        self.assertTrue(broker.answer(ours))
        answer, fds = wire.receive(theirs)
        for fd in fds:
            self.addCleanup(socket.close, fd)
        return answer

    def broker(self, hosts: tuple[str, ...] = (), own: tuple[str, ...] = (OWN,)) -> Broker:
        broker = Broker(hosts, False, time.monotonic() + 10, own_hosts=own)
        self.addCleanup(broker.close)
        return broker


class OwnHostsInTheBroker(Asking):
    """What the broker grants for a host the user named."""

    def test_a_name_leading_into_the_home_network_is_refused_in_every_form(self) -> None:
        for address in INSIDE_V4 + INSIDE_V6:
            family = socket.AF_INET6 if ":" in address else socket.AF_INET
            with mock.patch.object(socket, "getaddrinfo", return_value=answer_of(address)):
                self.assertEqual(self.ask(self.broker(), family=family), DENIED, address)

    def test_only_port_443(self) -> None:
        with mock.patch.object(socket, "getaddrinfo") as lookup:
            for port in (80, 22, 8443, 444, 1, 65535):
                self.assertEqual(self.ask(self.broker(), port=port), DENIED, port)
            lookup.assert_not_called()

    def test_only_the_very_name(self) -> None:
        with mock.patch.object(socket, "getaddrinfo") as lookup:
            for name in ("example.org", "x.feed.example.org", "feed.example.org.evil.test", "FEED"):
                self.assertEqual(self.ask(self.broker(), host=name), DENIED, name)
            lookup.assert_not_called()

    def test_an_own_host_is_no_pattern(self) -> None:
        broker = self.broker(own=("*.example.org", "*-feed.example.org"))
        with mock.patch.object(socket, "getaddrinfo") as lookup:
            for name in ("a.example.org", "x-feed.example.org", "*.example.org"):
                self.assertEqual(self.ask(broker, host=name), DENIED, name)
            lookup.assert_not_called()

    def test_without_own_hosts_nothing_is_reachable(self) -> None:
        with mock.patch.object(socket, "getaddrinfo") as lookup:
            self.assertEqual(self.ask(self.broker(own=())), DENIED)
            lookup.assert_not_called()

    def test_of_a_mixed_answer_only_the_public_address_is_connected(self) -> None:
        mixed = answer_of("10.0.0.1") + answer_of(PUBLIC) + answer_of("127.0.0.1")
        tried: list[Any] = []

        def connect(_connection: socket.socket, address: Any) -> None:
            tried.append(address)
            raise ConnectionRefusedError(61, "refused in the test")

        with (
            mock.patch.object(socket, "getaddrinfo", return_value=mixed),
            mock.patch.object(socket.socket, "connect", connect),
        ):
            self.ask(self.broker())
        self.assertEqual(tried, [(PUBLIC, 443)])

    def test_the_checked_address_is_the_one_connected(self) -> None:
        # DNS rebinding: the first answer is public, every later one points inside. The broker
        # looks up once per connection and connects to what it checked, never asks again.
        answers = [answer_of(PUBLIC), answer_of("192.168.1.1"), answer_of("127.0.0.1")]
        tried: list[Any] = []

        def connect(_connection: socket.socket, address: Any) -> None:
            tried.append(address)
            raise ConnectionRefusedError(61, "refused in the test")

        with (
            mock.patch.object(socket, "getaddrinfo", side_effect=answers) as lookup,
            mock.patch.object(socket.socket, "connect", connect),
        ):
            self.ask(self.broker())
            self.assertEqual(lookup.call_count, 1)
            self.assertEqual(self.ask(self.broker()), DENIED, "the second lookup leads inside")
        self.assertEqual(tried, [(PUBLIC, 443)])

    def test_declared_hosts_keep_every_port(self) -> None:
        broker = self.broker(hosts=("api.example.org",), own=())
        public = answer_of(PUBLIC)
        with (
            mock.patch.object(socket, "getaddrinfo", return_value=public),
            mock.patch.object(socket.socket, "connect", side_effect=ConnectionRefusedError()),
        ):
            answer = self.ask(broker, host="api.example.org", port=8080)
        self.assertNotIn("denied", answer, "network of plugin.json works as before")


class OwnHostsInTheGuard(unittest.TestCase):
    """The guard of the data part lets the same through, before it asks the broker."""

    def test_own_host_on_443_only(self) -> None:
        guard = NetworkGuard([], False, None, own_hosts=[OWN])
        self.assertEqual(guard._getaddrinfo(OWN, 443)[0][4][:2], (OWN, 443))
        for host, port in ((OWN, 80), (OWN, 8443), ("other.example.org", 443)):
            with self.assertRaises(PermissionError, msg=f"{host}:{port}"):
                guard._getaddrinfo(host, port)

    def test_declared_hosts_as_before(self) -> None:
        guard = NetworkGuard(["api.example.org"], False, None)
        self.assertEqual(guard._getaddrinfo("api.example.org", 8080)[0][4][1], 8080)


LIST = {
    "key": "own",
    "type": "list",
    "max": 3,
    "fields": [
        {"key": "address", "type": "url", "network": True},
        {"key": "link", "type": "url"},
        {"key": "name", "type": "text"},
    ],
}


class OwnHostsOfTheSettings(unittest.TestCase):
    """Which hosts the settings of a plugin open: those of its `url` fields with `network`."""

    def test_hosts_of_the_stored_entries(self) -> None:
        manifest = parsed(settings=[LIST])
        link = "https://l.example.org/"
        entries = [
            {"address": "https://a.example.org/feed", "link": link, "name": ""},
            {"address": "https://B.example.org:443/x", "link": link, "name": ""},
            {"address": "https://a.example.org/other", "link": link, "name": ""},
        ]
        hosts = values.own_hosts(manifest, {"own": entries})
        self.assertEqual(hosts, ("a.example.org", "b.example.org"), "not that of `link`")

    def test_what_was_never_valid_opens_nothing(self) -> None:
        manifest = parsed(settings=[LIST])
        entries = [
            {"address": "https://127.0.0.1/", "link": "", "name": ""},
            {"address": "https://example.org@10.0.0.1/", "link": "", "name": ""},
            {"address": "http://plain.example.org/", "link": "", "name": ""},
            "https://loose.example.org/",
        ]
        self.assertEqual(values.own_hosts(manifest, {"own": entries}), ())
        self.assertEqual(values.own_hosts(manifest, {"own": "https://a.example.org/"}), ())

    def test_network_is_only_for_an_address_field(self) -> None:
        field = {"key": "name", "type": "text", "network": True}
        with self.assertRaisesRegex(ValueError, "network is only for a url field"):
            parsed(settings=[{"key": "k", "type": "list", "max": 2, "fields": [field]}])

    def test_the_plugin_cannot_preset_hosts(self) -> None:
        preset = [{"address": "https://chosen.example.org/"}]
        opening = {"key": "address", "type": "url", "network": True}
        with self.assertRaisesRegex(ValueError, "a list whose addresses open hosts has no default"):
            parsed(
                settings=[
                    {"key": "k", "type": "list", "max": 2, "fields": [opening], "default": preset}
                ]
            )
        empty = parsed(
            settings=[{"key": "k", "type": "list", "max": 2, "fields": [opening], "default": []}]
        )
        self.assertEqual(values.own_hosts(empty, {"k": []}), ())
        for default in ("https://chosen.example.org/", ""):
            field = {**opening, "default": default}
            with self.assertRaisesRegex(ValueError, "an address that opens a host has no default"):
                parsed(settings=[{"key": "k", "type": "list", "max": 2, "fields": [field]}])
        quiet = {**opening, "network": False}
        plain = parsed(
            settings=[{"key": "k", "type": "list", "max": 2, "fields": [quiet], "default": preset}]
        )
        self.assertEqual(
            values.own_hosts(plain, {"k": preset}), (), "without network nothing opens"
        )

    def test_url_is_only_a_field(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown type 'url'"):
            parsed(settings=[{"key": "k", "type": "url"}])


if __name__ == "__main__":
    unittest.main()
