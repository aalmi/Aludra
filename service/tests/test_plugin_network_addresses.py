"""What the broker counts as the internet, by its own lists and the same on every Python."""

from __future__ import annotations

import ipaddress
import unittest
from unittest import mock

from service.frame_service.plugins.broker import on_the_internet

# Checked against the lists on Python 3.9.6 and 3.13.5, whose `is_global` differ for many of
# these: 6to4, the local NAT64 prefix, 3fff::/20, IPv4 mapped and parts of 2001::/23.
ON = (
    "8.8.8.8", "1.1.1.1", "100.63.255.255", "100.128.0.0", "192.0.1.1", "192.31.196.1",
    "192.52.193.1", "192.175.48.1", "223.255.255.255", "172.32.0.1", "198.17.255.255", "198.20.0.1",
    "2606:4700::1111", "2a00:1450:4001:81b::200e", "2001:4860:4860::8888", "2001:200::1",
    "2400:cb00::1", "2620:4f:8000::1", "3ffe::1", "3fff:1000::1", "2003::1", "2001:dc0::1",
    "64:ff9b::808:808", "::ffff:8.8.8.8",
)  # fmt: skip
OFF = (
    "0.0.0.0",  # noqa: S104
    "0.1.2.3", "10.0.0.8", "100.64.0.1", "127.0.0.1", "169.254.1.1", "172.16.0.1",
    "172.31.255.255", "192.0.0.1", "192.0.0.9", "192.0.0.170", "192.0.2.1", "192.88.99.1",
    "192.168.1.1", "198.18.0.1", "198.19.255.255", "198.51.100.1", "203.0.113.7", "224.0.0.1",
    "239.255.255.250", "240.0.0.1", "255.255.255.255", "::", "::1", "::808:808", "::c0a8:101",
    "::ffff:192.168.1.1", "::ffff:127.0.0.1", "::ffff:224.0.0.1", "::ffff:0:8.8.8.8",
    "::ffff:0:192.168.1.1", "64:ff9b::c0a8:101", "64:ff9b::7f00:1", "64:ff9b::e000:1",
    "64:ff9b:1::808:808", "64:ff9b:1::c0a8:101", "64:ff9b:0:1::808:808", "100::1", "2001::1",
    "2001:0:808:808::f7f7:f7f7", "2001:1::1", "2001:2::1", "2001:3::1", "2001:4:112::1",
    "2001:10::1", "2001:20::1", "2001:30::1", "2001:1ff:ffff::1", "2001:db8::1", "2002:808:808::1",
    "2002:c0a8:101::1", "3fff::1", "3fff:fff:ffff::1", "4000::1", "5f00::1", "fc00::1",
    "fd12:3456::1", "fe80::1", "fec0::1", "ff02::1", "ff0e::1", "1::1",
)  # fmt: skip


class WhatCountsAsTheInternet(unittest.TestCase):
    """The decision of `on_the_internet`, address by address."""

    def test_what_counts_as_the_internet_is_the_same_on_every_python(self) -> None:
        for expected, addresses in ((True, ON), (False, OFF)):
            for address in addresses:
                with self.subTest(address=address):
                    self.assertIs(on_the_internet(ipaddress.ip_address(address)), expected)

    def test_the_rule_does_not_ask_python_what_is_global(self) -> None:
        asked = mock.PropertyMock(side_effect=AssertionError("is_global was asked"))
        for kind in (ipaddress.IPv4Address, ipaddress.IPv6Address):
            patcher = mock.patch.object(kind, "is_global", asked)
            patcher.start()
            self.addCleanup(patcher.stop)
        for address in ("8.8.8.8", "192.168.1.1", "2606:4700::1111", "::ffff:8.8.8.8"):
            on_the_internet(ipaddress.ip_address(address))
        self.assertFalse(on_the_internet(ipaddress.ip_address("64:ff9b::c0a8:101")))
        asked.assert_not_called()
