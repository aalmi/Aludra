"""The networks of the running wpa_supplicant, changed over its control socket.

The service changes them in memory (the commands of wpa_cli) instead of writing a new
configuration and restarting wpa_supplicant or telling it to read the file again
(RECONFIGURE): both drop the connection that is up, and the phone that asked for the
change would lose its answer. `wifi_start.py` gives a restarted wpa_supplicant the same
networks from `secrets.json`.
"""

from __future__ import annotations

from typing import Callable

from .. import known_networks
from ..known_networks import Network
from ..network_names import decoded_ssid, ssid_bytes

Ask = Callable[[str], str]
LIST_COLUMNS = 2
HEADER_LINES = 1


class SupplicantError(RuntimeError):
    """wpa_supplicant did not do what it was told."""


class Supplicant:
    """The networks of wpa_supplicant on one interface. `ask` sends one command."""

    def __init__(self, ask: Ask) -> None:
        """Create the control."""
        self._ask = ask

    def _ok(self, command: str) -> None:
        answer = self._ask(command).strip()
        if answer != "OK":
            raise SupplicantError(f"{command.split(maxsplit=1)[0]}: {answer or 'no answer'}")

    def networks(self) -> dict[int, str]:
        """Return the networks wpa_supplicant has: number -> name."""
        found = {}
        for line in self._ask("LIST_NETWORKS").splitlines()[HEADER_LINES:]:
            columns = line.split("\t")
            if len(columns) >= LIST_COLUMNS and columns[0].isdigit():
                found[int(columns[0])] = decoded_ssid(columns[1])
        return found

    def numbers_of(self, ssid: str) -> list[int]:
        """Return the numbers of the networks with this name."""
        return [number for number, name in self.networks().items() if name == ssid]

    def add(self, network: Network, priority: int) -> int:
        """Add a network (disabled until selected). Return its number."""
        answer = self._ask("ADD_NETWORK").strip()
        if not answer.isdigit():
            raise SupplicantError(f"ADD_NETWORK: {answer or 'no answer'}")
        number = int(answer)
        fields = {"ssid": ssid_bytes(network.ssid).hex(), "priority": str(priority)}
        if network.password:
            fields["psk"] = known_networks.key(network)
        else:
            fields["key_mgmt"] = "NONE"
        if network.hidden:
            fields["scan_ssid"] = "1"
        try:
            for name, value in fields.items():
                self._ok(f"SET_NETWORK {number} {name} {value}")
        except SupplicantError:
            self.remove(number)
            raise
        return number

    def select(self, number: int) -> None:
        """Connect to this network only: wpa_supplicant disables all others meanwhile."""
        self._ok(f"SELECT_NETWORK {number}")

    def enable_all(self) -> None:
        """Let wpa_supplicant choose among all networks again (keeps a connection that is up)."""
        self._ok("ENABLE_NETWORK all")

    def remove(self, number: int) -> None:
        """Remove a network. If it is the one in use, the connection ends."""
        self._ok(f"REMOVE_NETWORK {number}")

    def set_priority(self, number: int, priority: int) -> None:
        """Change how much a network is preferred (higher: more)."""
        self._ok(f"SET_NETWORK {number} priority {priority}")

    def connected_number(self) -> int | None:
        """Return the number of the network the connection is up with, or None."""
        lines = self._ask("STATUS").splitlines()
        state = dict(line.split("=", 1) for line in lines if "=" in line)
        number = state.get("id", "")
        return int(number) if state.get("wpa_state") == "COMPLETED" and number.isdigit() else None
