"""Wi-Fi over an imitated control socket, and the slowly read values of the device."""

from __future__ import annotations

import contextlib
import io
import os
import socket
import threading
import time
import unittest
import warnings
from pathlib import Path
from typing import ClassVar
from unittest import mock

from service.frame_service import journal
from service.frame_service.known_networks import Network
from service.frame_service.network_names import decoded_ssid
from service.frame_service.system import status as status_module
from service.frame_service.system import wifi as wifi_module
from service.frame_service.system.clock import Clock
from service.frame_service.system.screen import Screen
from service.frame_service.system.status import Battery, StatusReader, card_source, read_battery
from service.frame_service.system.wifi import Wifi, WifiStatus
from service.tests import system_samples as samples
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

SCAN_RESULTS = "\n".join(
    (
        "bssid / frequency / signal level / flags / ssid",
        "02:00:00:00:00:01\t2412\t-50\t[WPA2-PSK-CCMP][ESS]\tHeimnetz",
        "02:00:00:00:00:02\t2437\t-70\t[ESS]\tOffen",
        "02:00:00:00:00:03\t5180\t-40\t[WPA2-PSK-CCMP][ESS]\tHeimnetz",
        "02:00:00:00:00:04\t2412\t-30\t[RSN-PSK-CCMP]\t\\x00\\x00\\x00",
        "02:00:00:00:00:05\t2412\t-35\t[WPA-PSK]\t",
        "02:00:00:00:00:06\t2412\tweak\t[WEP]\tAlt",
        "02:00:00:00:00:07\t2412\t-55\t[SAE]\tCaf\\xc3\\xa9",
        "02:00:00:00:00:08\t2412\t-60",
        "",
    )
)


class WifiCase(unittest.TestCase):
    """A Wi-Fi control whose directories are short relative paths in a temporary directory."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        journal._last_note.clear()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)  # Unix socket paths are short, relative ones always fit
        for name in ("run", "wpa", "etc"):
            Path(name).mkdir()
        self.secrets = samples.secret_store(Path())
        self.wifi = Wifi(Path("wpa"), Path("run"), Path("card"), self.secrets, test=False)
        self.interface: str | None = "wlan0"
        patch = mock.patch.object(self.wifi, "interface", self.current_interface)
        patch.start()
        self.addCleanup(patch.stop)

    def current_interface(self) -> str | None:
        return self.interface

    def know(self, *networks: Network) -> None:
        self.secrets.change_wifi_networks(lambda _known: list(networks))


class WifiStatusTest(WifiCase):
    """The Wi-Fi state is read from the control socket of wpa_supplicant (imitated here)."""

    ANSWERS: ClassVar[dict[bytes, bytes]] = {
        b"STATUS": b"bssid=aa:bb\nssid=Heimnetz\nwpa_state=COMPLETED\nip_address=192.168.0.50\n",
        b"SIGNAL_POLL": b"RSSI=-61\nLINKSPEED=72\n",
    }

    def supplicant(self, server: socket.socket) -> None:
        while True:
            try:
                data, sender = server.recvfrom(4096)
            except OSError:
                return  # socket closed at the end of the test
            server.sendto(b"<3>CTRL-EVENT-SCAN-RESULTS ", sender)
            server.sendto(self.ANSWERS.get(data, b"UNKNOWN COMMAND\n"), sender)

    def start_supplicant(self) -> None:
        server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(server.close)
        server.bind("wpa/wlan0")
        threading.Thread(target=self.supplicant, args=(server,), daemon=True).start()

    def test_status_over_the_socket(self) -> None:
        self.start_supplicant()
        expected = WifiStatus(True, True, "Heimnetz", "192.168.0.50", -61, "COMPLETED")
        self.assertEqual(self.wifi.status(), expected)
        self.assertEqual(self.wifi.ask("wlan0", "BOGUS"), "UNKNOWN COMMAND\n")
        leftovers = [path.name for path in Path("run").iterdir() if "wpa" in path.name]
        self.assertEqual(leftovers, [], "no socket of its own left behind")

    def test_fallback_to_the_command(self) -> None:
        asked: list[tuple[str, ...]] = []

        def command(*arguments: str, timeout_s: float = 15) -> str:
            asked.append(arguments)
            return "wpa_state=SCANNING\n" if arguments[-1] == "status" and timeout_s else ""

        self.wifi.command = command
        found = self.wifi.status()
        self.assertEqual(found, WifiStatus(True, False, "", "", None, "SCANNING"))
        self.assertEqual(asked, [("wpa_cli", "-i", "wlan0", "status")])
        self.assertEqual([path.name for path in Path("run").iterdir() if "wpa" in path.name], [])

    def test_a_late_answer_does_not_send_the_command_again(self) -> None:
        """Once the supplicant has the command, a second one would add a second network."""
        server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(server.close)
        server.bind("wpa/wlan0")  # takes the command and never answers
        asked: list[tuple[str, ...]] = []

        def command(*arguments: str, timeout_s: float = 15) -> str:
            asked.append(arguments)
            return "7\n" if timeout_s else ""

        self.wifi.command = command
        with contextlib.redirect_stdout(io.StringIO()) as said:
            answer = self.wifi.ask("wlan0", "ADD_NETWORK", timeout_s=0.3)
        self.assertEqual((answer, server.recv(4096), asked), ("", b"ADD_NETWORK", []))
        self.assertIn("wpa_supplicant, ADD_NETWORK: ", said.getvalue())
        leftovers = [path.name for path in Path("run").iterdir() if "wpa" in path.name]
        self.assertEqual(leftovers, [], "no socket of its own left behind")

    def test_every_escape_of_the_supplicant_is_undone_without_a_warning(self) -> None:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertEqual(decoded_ssid(r"a\e\n\r\tb\x41\"\\"), 'a\x1b\n\r\tbA"\\')
            for unusual in (r"a\qb", r"a\x4", "a\\", r"\xff", r"a\101", "caf\udcc3"):
                self.assertEqual(decoded_ssid(unusual), unusual)
            self.assertEqual(decoded_ssid("Café 📷"), "Café 📷", "already text")

    def test_a_name_outside_ascii_is_decoded(self) -> None:
        # How wpa_supplicant writes 'Café "x" \ 📷' (printf_encode).
        answer = 'wpa_state=COMPLETED\nssid=Caf\\xc3\\xa9 \\"x\\" \\\\ \\xf0\\x9f\\x93\\xb7\n'

        def ask(_interface: str, command: str, timeout_s: float = 5) -> str:
            return answer if command == "STATUS" and timeout_s else ""

        with mock.patch.object(self.wifi, "ask", ask):
            self.assertEqual(self.wifi.status().ssid, 'Café "x" \\ 📷')

    def test_stale_socket_of_an_interrupted_call_is_replaced(self) -> None:
        self.start_supplicant()
        own = Path("run") / f"aludra-wpa-{os.getpid()}-{threading.get_ident()}"
        own.write_text("left behind")
        self.assertIn("RSSI=-61", self.wifi.ask("wlan0", "SIGNAL_POLL"))
        self.assertFalse(own.exists())

    def test_not_connected_shows_the_saved_network(self) -> None:
        self.know(Network("Heimnetz", "geheim123", last_connected=9), Network("Alt"))
        answers = {"STATUS": "wpa_state=DISCONNECTED\nssid=Fremd\n"}
        asked: list[str] = []

        def ask(_interface: str, command: str, timeout_s: float = 5) -> str:
            asked.append(command)
            return answers.get(command, "") if timeout_s else ""

        with mock.patch.object(self.wifi, "ask", ask):
            found = self.wifi.status()
            self.assertEqual(found, WifiStatus(True, False, "Heimnetz", "", None, "DISCONNECTED"))
            self.assertEqual(asked, ["STATUS"], "no signal is asked for without a connection")
            answers["STATUS"] = "wpa_state=COMPLETED\n"
            answers["SIGNAL_POLL"] = "FAIL\n"
            connected = self.wifi.status()
        self.assertEqual(connected, WifiStatus(True, True, "Heimnetz", "", None, "COMPLETED"))

    def test_device_without_wifi(self) -> None:
        self.know(Network("Heimnetz"))
        self.interface = None
        self.assertEqual(self.wifi.status(), WifiStatus(False, False, "Heimnetz", "", None, None))
        self.assertEqual(self.wifi.scan(), [])


class WifiScanTest(WifiCase):
    """The scan result of wpa_supplicant becomes a list of networks, strongest first."""

    def scan(self, results: str) -> list[dict[str, object]]:
        self.asked: list[str] = []

        def ask(_interface: str, command: str, timeout_s: float = 5) -> str:
            self.asked.append(command)
            return results if command == "SCAN_RESULTS" and timeout_s else "OK\n"

        with (
            mock.patch.object(self.wifi, "ask", ask),
            mock.patch.object(wifi_module, "SCAN_WAIT_S", 0),
        ):
            return self.wifi.scan()

    def test_scan(self) -> None:
        expected = [
            {"ssid": "Heimnetz", "signal_dbm": -40, "secured": True},
            {"ssid": "Café", "signal_dbm": -55, "secured": True},
            {"ssid": "Offen", "signal_dbm": -70, "secured": False},
            {"ssid": "Alt", "signal_dbm": -100, "secured": True},
        ]
        self.assertEqual(self.scan(SCAN_RESULTS), expected)
        self.assertEqual(self.asked, ["SCAN", "SCAN_RESULTS"])

    def test_scan_without_results(self) -> None:
        self.assertEqual(self.scan(""), [])
        self.assertEqual(self.scan("bssid / frequency / signal level / flags / ssid\n"), [])
        self.assertEqual(self.scan("FAIL-BUSY\n"), [])

    def test_scan_is_limited(self) -> None:
        lines = [f"02:00:00:00:01:{n:02d}\t2412\t-{30 + n}\t[ESS]\tNetz {n}" for n in range(40)]
        found = self.scan("\n".join(["header", *lines]))
        self.assertEqual(len(found), wifi_module.MAX_NETWORKS)
        self.assertEqual((found[0]["ssid"], found[-1]["ssid"]), ("Netz 0", "Netz 24"))

    def test_unusual_names_are_shown_as_they_came(self) -> None:
        found = self.scan("header\n02:00:00:00:00:01\t2412\t-50\t[ESS]\tA\\xff\\xfeB\\")
        self.assertEqual([entry["ssid"] for entry in found], ["A\\xff\\xfeB\\"])


class WifiModeTest(WifiCase):
    """In test mode the Wi-Fi of the machine is left alone."""

    def test_no_interface_in_test_mode(self) -> None:
        wifi = Wifi(Path("wpa"), Path("run"), Path("card"), self.secrets, test=True)
        self.assertIsNone(wifi.interface())
        self.assertIsNone(wifi.supplicant())
        self.assertFalse(wifi.status().present)


class FixedWifi(Wifi):
    """A Wi-Fi control that reports what the test sets and counts the questions."""

    def __init__(self, root: Path) -> None:
        """Create the stand-in. It starts without a connection."""
        super().__init__(root / "wpa", root, root / "card", samples.secret_store(root), test=False)
        self.connected = False
        self.questions = 0

    def interface(self) -> str | None:
        """Return the name of the imitated interface."""
        return "wlan0"

    def status(self) -> WifiStatus:
        """Return the state the test has set."""
        self.questions += 1
        state = "COMPLETED" if self.connected else "SCANNING"
        return WifiStatus(True, self.connected, "Heimnetz", "", -60, state)


class StatusTest(unittest.TestCase):
    """Battery, card and the values that are read at most every ten seconds."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        self.wifi = FixedWifi(self.root)
        self.reader = self.new_reader()

    def new_reader(self) -> StatusReader:
        clock = Clock(test=True, hardware_clock=False)
        patches = (
            mock.patch.object(clock, "synchronised", return_value=True),
            mock.patch.object(status_module, "own_addresses", return_value=None),
            mock.patch.object(status_module, "output_of", return_value="192.168.0.50 10.0.0.2\n"),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return StatusReader(
            wifi=self.wifi,
            clock=clock,
            screen=Screen(samples.display_below(self.root), samples.settings_store(self.root)),
            battery_pattern=str(self.root / "supply" / "*"),
            card=self.root / "card",
            test=True,
            free_bytes=lambda: 5 * 1024 * 1024 + 17,
        )

    def supply(self, name: str, **values: str) -> None:
        folder = self.root / "supply" / name
        folder.mkdir(parents=True, exist_ok=True)
        for key, value in values.items():
            (folder / key).write_text(value + "\n")

    def test_battery(self) -> None:
        pattern = str(self.root / "supply" / "*")
        self.assertIsNone(read_battery(pattern))
        self.supply("ADP1", online="1")
        self.assertIsNone(read_battery(pattern), "the mains adapter is no battery")
        self.supply("BAT0", capacity="87", status="Charging")
        self.assertEqual(read_battery(pattern), Battery(87, True))
        for state, charging in (("Discharging", False), ("Full", True), ("Not charging", False)):
            self.supply("BAT0", status=state)
            self.assertEqual(read_battery(pattern), Battery(87, charging), state)
        self.supply("BAT0", capacity="unknown")
        self.assertIsNone(read_battery(pattern))

    def test_card_source(self) -> None:
        self.assertEqual(card_source(Path("/media/card"), test=True), "folder")
        tables = {
            "/dev/root / ext4 ro 0 0\n/dev/mmcblk1p1 /media/card vfat ro 0 0\n": "sd",
            "/dev/sda1 /media/card vfat ro 0 0\n": "usb",
            "/dev/mmcblk1p1 /media/card vfat ro 0 0\n/dev/sdb1 /media/card exfat ro 0 0\n": "usb",
            "/dev/root / ext4 ro 0 0\n/dev/sda1 /media/card2 vfat ro 0 0\nshort\n": "",
            "": "",
        }
        for table, expected in tables.items():
            with mock.patch.object(status_module, "Path") as path:
                path.return_value.read_text.return_value = table
                self.assertEqual(card_source(Path("/media/card"), test=False), expected, table)
        with mock.patch.object(status_module, "Path") as path:
            path.return_value.read_text.side_effect = FileNotFoundError(2, "no mount table")
            self.assertEqual(card_source(Path("/media/card"), test=False), "")

    def test_values(self) -> None:
        self.supply("BAT0", capacity="55", status="Discharging")
        found = self.reader.get()
        self.assertEqual(found.wifi, WifiStatus(True, False, "Heimnetz", "", -60, "SCANNING"))
        self.assertEqual(
            (found.address, found.card_source, found.free_mb), ("192.168.0.50", "folder", 5)
        )
        self.assertEqual((found.battery, found.time_synchronised), (Battery(55, False), True))
        self.assertFalse(found.brightness_adjustable)
        samples.make_backlight(self.root)
        self.reader.forget()
        self.assertTrue(self.reader.get().brightness_adjustable)

    def test_values_are_kept_for_ten_seconds(self) -> None:
        first = self.reader.get()
        self.supply("BAT0", capacity="55", status="Discharging")
        self.assertIs(self.reader.get(), first)
        self.assertEqual(self.wifi.questions, 1)
        self.reader._cached = (time.monotonic() - status_module.MAX_AGE_S - 1, first)
        self.assertEqual(self.reader.get().battery, Battery(55, False))
        self.assertEqual(self.wifi.questions, 2)

    def test_forget(self) -> None:
        self.reader.get()
        self.reader.forget()
        self.reader.get()
        self.reader.get()
        self.assertEqual(self.wifi.questions, 2)

    def test_a_hanging_read_keeps_nobody_waiting_who_has_older_values(self) -> None:
        first = self.reader.get()
        self.reader._cached = (time.monotonic() - status_module.MAX_AGE_S - 1, first)
        release = threading.Event()
        with mock.patch.object(
            self.wifi, "status", side_effect=lambda: release.wait(5) and first.wifi
        ):
            hanging = threading.Thread(target=self.reader.get)
            hanging.start()
            wait_until(self.reader._reading.locked, timeout=5)
            started = time.monotonic()
            self.assertIs(self.reader.get(), first, "the values kept before")
            self.assertLess(time.monotonic() - started, 0.5)
            release.set()
            hanging.join(5)
        self.assertIsNot(self.reader.get(), first, "the read that hung has been kept")

    def test_a_read_begun_before_forget_is_not_kept(self) -> None:
        self.reader.get()
        release = threading.Event()
        with mock.patch.object(self.wifi, "status", side_effect=lambda: release.wait(5) and None):
            self.reader._cached = None
            reading = threading.Thread(target=self.reader.get)
            reading.start()
            wait_until(self.reader._reading.locked, timeout=5)
            self.reader.forget()
            release.set()
            reading.join(5)
        self.assertIsNone(self.reader._cached)
