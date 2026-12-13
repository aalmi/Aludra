"""The Wi-Fi routes with a stand-in Wi-Fi: networks in reach, and why one is refused."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast

from service.frame_service.api_v2 import system_routes
from service.frame_service.known_networks import Network
from service.frame_service.server.http import Request
from service.frame_service.system.wifi import Wpa3OnlyError


class StubRequest:
    """Just what the route uses: the app and the answer."""

    def __init__(self, app: object) -> None:
        self.app = app
        self.sent: Any = None

    def send_json(self, value: Any) -> None:
        self.sent = value

    def send_error_json(self, status: int, code: str, message: str | None) -> None:
        self.sent = (status, code, message)


class NetworksRouteTest(unittest.TestCase):
    """Each network in reach says whether it is known. Nothing more of the known ones."""

    def test_known_networks_are_marked(self) -> None:
        found = [
            {"ssid": "Heimnetz", "signal_dbm": -40, "secured": True},
            {"ssid": "Gastnetz", "signal_dbm": -70, "secured": True},
            {"ssid": "Leseecke", "signal_dbm": -100, "secured": False},
        ]
        known = [Network("Heimnetz", "erfundenes-kennwort"), Network("Leseecke")]
        wifi = SimpleNamespace(scan=lambda: found, known=lambda: known)
        request = StubRequest(SimpleNamespace(wifi=wifi))
        system_routes.get_wifi_networks(cast(Request, request))
        expected = [
            {"ssid": "Heimnetz", "signal": 100, "secured": True, "known": True},
            {"ssid": "Gastnetz", "signal": 60, "secured": True, "known": False},
            {"ssid": "Leseecke", "signal": 0, "secured": False, "known": True},
        ]
        self.assertEqual(request.sent, {"networks": expected})
        self.assertNotIn("erfundenes-kennwort", repr(request.sent))


class ConnectRouteTest(unittest.TestCase):
    """A network that admits only WPA3 gets a sentence that says so, at once."""

    def test_wpa3_only(self) -> None:
        def connect(ssid: str, _password: object, _hidden: object) -> None:
            raise Wpa3OnlyError(ssid)

        request = StubRequest(SimpleNamespace(wifi=SimpleNamespace(connect=connect)))
        body = {"ssid": "NurDrei", "password": "erfundenes-passwort"}
        system_routes.post_wifi(cast(Request, request), body)
        self.assertEqual(request.sent, (400, "wpa3_only", system_routes.WPA3_ONLY))
        self.assertIn("WPA3", system_routes.WPA3_ONLY)
