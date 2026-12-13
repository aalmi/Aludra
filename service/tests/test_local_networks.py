"""The prefixes of the own interfaces: a host the user named cannot lead to a device at home.

With IPv6 the devices of the household have addresses on the internet, in the prefix of the
provider. The broker refuses that prefix (and the IPv4 networks reached directly) for own hosts.
"""

from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from unittest import mock

from service.frame_service import journal
from service.frame_service.plugins import broker as broker_module
from service.frame_service.plugins.local_networks import local_networks
from service.tests.test_own_hosts import DENIED, Asking, answer_of
from tests.lib.temp import temp_dir

# As the kernel writes them: loopback, link-local, a global address in 2a01:db0:1234:5600::/64.
IF_INET6 = """\
00000000000000000000000000000001 01 80 10 80       lo
fe800000000000000000000000000001 02 40 20 80     eth0
2a010db0123456000000000000000042 02 40 00 00     eth0
broken line
"""
# The header, the default route through 192.168.178.1, the home network, a public /29 reached
# directly, and a route to 10.8.0.0/16 through a gateway (not reached directly).
ROUTE = """\
Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT
wlan0\t00000000\t01B2A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0
wlan0\t00B2A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF\t0\t0\t0
wlan0\t0071CB5D\t00000000\t0001\t0\t0\t600\tF8FFFFFF\t0\t0\t0
wlan0\t0000080A\t02B2A8C0\t0003\t0\t0\t600\t0000FFFF\t0\t0\t0
"""
HOME = ipaddress.ip_network("2a01:db0:1234:5600::/64")
INSIDE = "2a01:db0:1234:5600::17"  # a printer at home, an address on the internet
OUTSIDE = "2a01:db0:9999::1"
HOME_V4 = ipaddress.ip_network("93.203.113.0/29")
PUBLIC_V4 = "93.203.113.5"


class Prefixes(Asking):
    """Which networks are read, and what the broker makes of them."""

    def files(self, if_inet6: str = IF_INET6, route: str = ROUTE) -> tuple[Path, Path]:
        folder = temp_dir(self)
        (folder / "if_inet6").write_text(if_inet6, encoding="ascii")
        (folder / "route").write_text(route, encoding="ascii")
        return folder / "if_inet6", folder / "route"

    def test_the_networks_of_the_interfaces_are_read(self) -> None:
        found = {str(network) for network in local_networks(*self.files())}
        self.assertIn(str(HOME), found)
        self.assertIn("192.168.178.0/24", found)
        self.assertIn(str(HOME_V4), found)
        self.assertIn("::1/128", found)
        self.assertNotIn("0.0.0.0/0", found, "the default route is no home network")
        self.assertNotIn("10.8.0.0/16", found, "reached through a gateway")

    def test_missing_files_give_none(self) -> None:
        folder = temp_dir(self)
        self.assertEqual(local_networks(folder / "none", folder / "none"), ())

    def test_an_unreadable_file_is_named_in_the_journal(self) -> None:
        folder = temp_dir(self)
        denied = mock.patch.object(Path, "read_text", side_effect=PermissionError("denied"))
        with denied, mock.patch.object(journal, "log") as log:
            self.assertEqual(local_networks(folder / "a", folder / "b"), ())
        self.assertTrue(any("PermissionError" in call.args[0] for call in log.call_args_list))

    def test_an_own_host_leading_into_the_home_prefix_is_refused(self) -> None:
        with mock.patch.object(broker_module, "local_networks", return_value=(HOME,)):
            broker = self.broker()
        with mock.patch.object(socket, "getaddrinfo", return_value=answer_of(INSIDE)):
            self.assertEqual(self.ask(broker, family=socket.AF_INET6), DENIED)
        with mock.patch.object(broker_module, "local_networks", return_value=(HOME_V4,)):
            broker = self.broker()
        with mock.patch.object(socket, "getaddrinfo", return_value=answer_of(PUBLIC_V4)):
            self.assertEqual(self.ask(broker), DENIED, "a public IPv4 network reached directly")

    def test_a_declared_host_keeps_its_rules(self) -> None:
        with mock.patch.object(broker_module, "local_networks", return_value=(HOME,)):
            broker = self.broker(hosts=("api.example.org",), own=("feed.example.org",))
        with (
            mock.patch.object(socket, "getaddrinfo", return_value=answer_of(OUTSIDE)),
            mock.patch.object(socket.socket, "connect"),
        ):
            answer = self.ask(broker, host="feed.example.org", family=socket.AF_INET6)
            self.assertTrue(answer["ok"], "an own host outside the home prefix")
        with (
            mock.patch.object(socket, "getaddrinfo", return_value=answer_of(INSIDE)),
            mock.patch.object(socket.socket, "connect"),
        ):
            answer = self.ask(broker, host="api.example.org", family=socket.AF_INET6)
            self.assertTrue(answer["ok"], "only own hosts are held to the prefix")

    def test_without_own_hosts_the_files_are_not_read(self) -> None:
        with mock.patch.object(broker_module, "local_networks") as reading:
            self.broker(own=())
        reading.assert_not_called()
