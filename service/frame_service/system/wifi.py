"""Wi-Fi: state, scan, and the networks the frame knows.

wpa_supplicant is asked directly over its control socket (the protocol of wpa_cli, but
without starting a process every few seconds). If that fails, wpa_cli is called. The known
networks live in the secret store (`known_networks.py`), where the starter of the Wi-Fi unit
reads them (`wifi_start.py`). Connecting and forgetting change the running wpa_supplicant
(`wifi_attempt.py`).
"""

from __future__ import annotations

import functools
import os
import re
import socket
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import card_files, files, journal, known_networks
from ..known_networks import CredentialsError, Network
from ..network_names import decoded_ssid
from ..secret_store import SecretStore
from .commands import SystemManager, output_of
from .supplicant import Supplicant
from .wifi_attempt import Attempts

UNIT = "aludra-wifi.service"
RECONNECT_DELAY_S = 0.5
SCAN_WAIT_S = 4
MAX_NETWORKS = 25
SCAN_COLUMNS = 5
WEAKEST_DBM = -100
# After a failed write of the card's network (a full or broken data area) the next try waits this
# long: the state is read every few seconds, and each try opens the system for writing.
ADOPT_RETRY_S = 60.0
SECURED_MARKS = ("WPA", "RSN", "SAE", "WEP")
# How long a scan tells which networks admit only WPA3: a router may be set anew meanwhile.
SCAN_KEPT_S = 600.0


@dataclass(frozen=True)
class WifiStatus:
    """The Wi-Fi connection at one moment."""

    present: bool
    connected: bool
    ssid: str
    address: str
    signal_dbm: int | None
    state: str | None  # raw wpa_state, None without an interface


class UnknownNetworkError(LookupError):
    """The frame does not know a network of this name."""


class Wpa3OnlyError(ValueError):
    """The network admits only WPA3, which the frame cannot (service/README.md, Wi-Fi)."""


def wpa3_only(flags: str) -> bool:
    """Tell whether the flags of a scan result admit only WPA3 (SAE) and no WPA2 key (PSK).

    The frame gives wpa_supplicant a WPA2 key only: the Wi-Fi of the tablet (r8723bs) offers
    no SAE, so such a network can never be joined. A network with both ("WPA2-PSK+SAE") can.
    """
    return "SAE" in flags and "PSK" not in flags


def reconnect_soon(manager: SystemManager) -> None:
    """Restart the Wi-Fi unit so that it reads the credentials again.

    A moment later: whoever is connected over Wi-Fi still gets the answer to the request.
    """
    timer = threading.Timer(RECONNECT_DELAY_S, manager.control, ("restart", UNIT))
    timer.daemon = True
    timer.start()


class Wifi:
    """Talks to wpa_supplicant and keeps the credentials."""

    def __init__(
        self, sockets: Path, run: Path, card: Path, secrets: SecretStore, test: bool
    ) -> None:
        """Create the control. `sockets` holds the control sockets of wpa_supplicant.

        `card` is where the photo card is mounted (its Wi-Fi file). In test mode there is no
        interface: the Wi-Fi of the machine is left alone.
        """
        self._sockets = sockets
        self._run = run
        self._card = card
        self._secrets = secrets
        self._test = test
        self.command: Callable[..., str] = output_of
        self.attempts = Attempts(secrets, self.supplicant)
        self.monotonic: Callable[[], float] = time.monotonic
        self._adopt_failed_at: float | None = None
        # The networks the last scan saw admitting only WPA3, and when (monotonic).
        self._wpa3_only: tuple[float, frozenset[str]] = (0.0, frozenset())

    def interface(self) -> str | None:
        """Return the name of the Wi-Fi interface, or None if the device has none."""
        if self._test:
            return None
        found = sorted(Path("/sys/class/net").glob("*/wireless"))
        return found[0].parent.name if found else None

    def ask(self, interface: str, command: str, timeout_s: float = 5) -> str:
        """Send a command (`STATUS`, `SET_NETWORK 0 priority 2` ...) and return the answer.

        Without a control socket (other setup, supplicant restarting) the command goes the
        slower way through `wpa_cli`. Only then: once the command is on its way, a late or
        missing answer is '' and nothing is sent again. A second `ADD_NETWORK` would leave an
        empty network behind. The key of a network never goes that way (the answer is ''): it
        would become an argument of a process, readable in the process list.
        """
        own = self._run / f"aludra-wpa-{os.getpid()}-{threading.get_ident()}"
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as connection:
                files.remove(own)  # left by an interrupted call
                connection.bind(str(own))  # wpa_supplicant answers to this address
                try:
                    connection.settimeout(timeout_s)
                    connection.connect(str(self._sockets / interface))
                    return self._exchange(connection, command)
                finally:
                    own.unlink()
        except OSError as error:
            name, *arguments = command.split()
            if name == "SET_NETWORK" and arguments[1:2] == ["psk"]:
                journal.note(f"wpa_supplicant, {name} psk not sent without its socket", error)
                return ""
            return self.command(
                "wpa_cli", "-i", interface, name.lower(), *arguments, timeout_s=timeout_s
            )

    def _exchange(self, connection: socket.socket, command: str) -> str:
        """Send the command over the connected socket. Return '' if no answer comes in time."""
        try:
            connection.send(command.encode())
            return self._answer(connection)
        except OSError as error:
            journal.note(f"wpa_supplicant, {command.split(maxsplit=1)[0]}", error)
            return ""

    @staticmethod
    def _answer(connection: socket.socket) -> str:
        while True:
            answer = connection.recv(65536)
            if not answer.startswith(b"<"):  # "<3>..." would be unsolicited event messages
                return answer.decode("utf-8", "replace")

    def restore_networks(self) -> None:
        """Undo what an attempt of the run before left behind, if wpa_supplicant runs.

        Without its control socket there is nothing to undo: a wpa_supplicant that starts
        later gets all networks enabled from the starter of the Wi-Fi unit.
        """
        interface = self.interface()
        if interface and (self._sockets / interface).exists():
            self.attempts.restore()

    def supplicant(self) -> Supplicant | None:
        """Return the networks of the running wpa_supplicant. None without an interface."""
        interface = self.interface()
        return Supplicant(functools.partial(self.ask, interface)) if interface else None

    def known(self) -> list[Network]:
        """Return the known networks, most recently connected first."""
        return self._secrets.wifi_networks()

    def saved_ssid(self) -> str:
        """Return the name of the network connected to last, or ''."""
        known = self.known()
        return known[0].ssid if known else ""

    def status(self) -> WifiStatus:
        """Return the state of the connection."""
        interface = self.interface()
        saved = self.saved_ssid()
        if not interface:
            return WifiStatus(False, False, saved, "", None, None)
        lines = self.ask(interface, "STATUS").splitlines()
        state = dict(line.split("=", 1) for line in lines if "=" in line)
        connected = state.get("wpa_state") == "COMPLETED"
        signal = None
        if connected:
            found = re.search(r"RSSI=(-?\d+)", self.ask(interface, "SIGNAL_POLL"))
            signal = int(found.group(1)) if found else None
        # wpa_supplicant writes bytes outside ASCII as escapes, like in a scan.
        ssid = decoded_ssid(state["ssid"]) if connected and "ssid" in state else saved
        if connected:
            self._adopt_card_network(ssid)
        return WifiStatus(
            True, connected, ssid, state.get("ip_address", ""), signal, state.get("wpa_state", "")
        )

    def _adopt_card_network(self, ssid: str) -> None:
        """Remember the network of the card's Wi-Fi file once the frame is in it.

        wifi_start offers that network to wpa_supplicant while the frame does not know it.
        A connection to an unknown network of that name can only have come from it, unless
        an attempt from the settings is under way (that one stores its own credentials), or
        the network has just been forgotten and wpa_supplicant has not let it go yet. A file
        whose network was forgotten is not taken again until it changes (`forget`). This
        runs while the state is read: a failed write is reported, not raised.
        """
        if self.attempts.busy() or known_networks.find(self.known(), ssid):
            return
        failed_at = self._adopt_failed_at
        if failed_at is not None and self.monotonic() - failed_at < ADOPT_RETRY_S:
            return
        card = card_files.wifi_network(self._card)
        if card is None or card.ssid != ssid or not known_networks.usable(card):
            return
        if card_files.wifi_mark(card) == self._secrets.forgotten_card_network():
            return  # forgotten on the device: it stays so until the file changes
        connected = card.connected_at(self.attempts.clock())
        try:
            self._secrets.change_wifi_networks(
                lambda networks: known_networks.remembered(networks, connected)
            )
        except OSError as error:
            self._adopt_failed_at = self.monotonic()
            journal.note("Wi-Fi: remember the network of the card file", error)
            return
        self._adopt_failed_at = None
        journal.log(f"Wi-Fi: {ssid!r} of the card file is a known network now")

    def scan(self) -> list[dict[str, object]]:
        """Scan and return the networks in reach, strongest first (takes some seconds)."""
        interface = self.interface()
        if not interface:
            return []
        self.ask(interface, "SCAN", timeout_s=15)
        time.sleep(SCAN_WAIT_S)
        networks: dict[str, dict[str, object]] = {}
        only_wpa3: dict[str, bool] = {}  # every access point of the name admits only WPA3
        for line in self.ask(interface, "SCAN_RESULTS", timeout_s=15).splitlines()[1:]:
            columns = line.split("\t")
            if len(columns) < SCAN_COLUMNS or not columns[4] or "\\x00" in columns[4]:
                continue
            ssid = decoded_ssid(columns[4])
            only_wpa3[ssid] = only_wpa3.get(ssid, True) and wpa3_only(columns[3])
            signal = int(columns[2]) if columns[2].lstrip("-").isdigit() else WEAKEST_DBM
            known = networks.get(ssid)
            if known is None or signal > int(str(known["signal_dbm"])):
                secured = any(mark in columns[3] for mark in SECURED_MARKS)
                networks[ssid] = {"ssid": ssid, "signal_dbm": signal, "secured": secured}
        seen = frozenset(ssid for ssid, only in only_wpa3.items() if only)
        self._wpa3_only = (self.monotonic(), seen)
        strongest_first = sorted(
            networks.values(), key=lambda entry: -int(str(entry["signal_dbm"]))
        )
        return strongest_first[:MAX_NETWORKS]

    def connect(self, ssid: object, password: object, hidden: object) -> None:
        """Get into a network (in the background).

        `password` None: a known network with what is stored about it. Otherwise new
        credentials. `hidden` (None: no) says that the network does not announce its name.
        Raises CredentialsError, UnknownNetworkError, and Wpa3OnlyError for a secured network
        a scan of the last minutes saw admitting only WPA3: the attempt could only end
        without a word.
        """
        if not isinstance(ssid, str):
            raise CredentialsError("network")
        if password is None:
            known_networks.checked(ssid, "")  # a name that cannot be one is no unknown one
            network = known_networks.find(self.known(), ssid)
            if network is None:
                raise UnknownNetworkError(ssid)
        elif isinstance(password, str) and isinstance(hidden, (bool, type(None))):
            network = known_networks.checked(ssid, password, hidden is True)
        else:
            raise CredentialsError("network")
        scanned_at, seen = self._wpa3_only
        recent = self.monotonic() - scanned_at < SCAN_KEPT_S
        if network.password and recent and network.ssid in seen:
            raise Wpa3OnlyError(network.ssid)
        self.attempts.connect(network)

    def forget(self, ssid: object) -> None:
        """Forget a known network. Raises CredentialsError, UnknownNetworkError.

        If the card's Wi-Fi file names it, the file's mark is kept with it: neither the start
        (`wifi_start`) nor `_adopt_card_network` take that network from the file again until
        the file names something else.
        """
        if not isinstance(ssid, str):
            raise CredentialsError("network")
        if not known_networks.find(self.known(), ssid):
            raise UnknownNetworkError(ssid)
        card = card_files.wifi_network(self._card)
        mark = card_files.wifi_mark(card) if card and card.ssid == ssid else ""
        self.attempts.forget(ssid, mark)
