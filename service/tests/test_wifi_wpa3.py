"""Networks that admit only WPA3: the scan notes them, connecting refuses them with a reason."""

from __future__ import annotations

from unittest import mock

from service.frame_service.known_networks import Network
from service.frame_service.system import wifi as wifi_module
from service.tests import test_system_wifi as wifi_cases


class Wpa3OnlyTest(wifi_cases.WifiCase):
    """A network the scan saw admitting only WPA3 is refused with a reason, not tried for 25 s."""

    RESULTS = "\n".join(
        (
            "bssid / frequency / signal level / flags / ssid",
            "02:00:00:00:00:01\t2412\t-50\t[WPA2-SAE-CCMP][ESS]\tNurDrei",
            "02:00:00:00:00:02\t2412\t-50\t[WPA2-PSK+SAE-CCMP][ESS]\tGemischt",
            "02:00:00:00:00:03\t2412\t-50\t[RSN-SAE-CCMP]\tHalb",
            "02:00:00:00:00:04\t2437\t-60\t[WPA2-PSK-CCMP][ESS]\tHalb",
            "02:00:00:00:00:05\t2412\t-50\t[WPA-PSK-TKIP][WPA2-SAE-CCMP]\tAlt",
        )
    )

    def scan(self, results: str) -> None:
        """Let the frame scan and see these results."""

        def ask(_interface: str, command: str, **_: object) -> str:
            return results if command == "SCAN_RESULTS" else "OK\n"

        with (
            mock.patch.object(self.wifi, "ask", ask),
            mock.patch.object(wifi_module, "SCAN_WAIT_S", 0),
        ):
            self.wifi.scan()

    def setUp(self) -> None:
        super().setUp()
        self.tried: list[Network] = []
        patch = mock.patch.object(self.wifi.attempts, "connect", self.tried.append)
        patch.start()
        self.addCleanup(patch.stop)

    def test_flags(self) -> None:
        self.assertTrue(wifi_module.wpa3_only("[WPA2-SAE-CCMP][ESS]"))
        self.assertTrue(wifi_module.wpa3_only("[RSN-SAE-EXT-KEY-GCMP-256]"))
        self.assertFalse(wifi_module.wpa3_only("[WPA2-PSK+SAE-CCMP][ESS]"), "transition mode")
        self.assertFalse(wifi_module.wpa3_only("[WPA2-PSK-CCMP][ESS]"))
        self.assertFalse(wifi_module.wpa3_only("[ESS]"))

    def test_only_wpa3_is_refused(self) -> None:
        self.scan(self.RESULTS)
        with self.assertRaises(wifi_module.Wpa3OnlyError):
            self.wifi.connect("NurDrei", "erfundenes-passwort", None)
        for ssid in ("Gemischt", "Halb", "Alt", "Unbekannt"):
            self.wifi.connect(ssid, "erfundenes-passwort", None)
        tried = [network.ssid for network in self.tried]
        self.assertEqual(tried, ["Gemischt", "Halb", "Alt", "Unbekannt"], "one with WPA2 will do")

    def test_a_known_network_too(self) -> None:
        self.know(Network("NurDrei", "erfundenes-passwort"))
        self.scan(self.RESULTS)
        with self.assertRaises(wifi_module.Wpa3OnlyError):
            self.wifi.connect("NurDrei", None, None)

    def test_an_old_scan_says_nothing(self) -> None:
        now = [1000.0]
        self.wifi.monotonic = lambda: now[0]
        self.scan(self.RESULTS)
        now[0] += wifi_module.SCAN_KEPT_S
        self.wifi.connect("NurDrei", "erfundenes-passwort", None)
        self.assertEqual(
            [network.ssid for network in self.tried], ["NurDrei"], "the router may be set anew"
        )

    def test_a_scan_without_it_forgets_it(self) -> None:
        self.scan(self.RESULTS)
        self.scan(self.RESULTS.replace("[WPA2-SAE-CCMP]", "[WPA2-PSK+SAE-CCMP]"))
        self.wifi.connect("NurDrei", "erfundenes-passwort", None)
        self.assertEqual(len(self.tried), 1)
