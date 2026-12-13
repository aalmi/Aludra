"""A stand-in for wpa_supplicant behind a real control socket, for the tests of the Wi-Fi.

It keeps networks as wpa_supplicant does (numbers, enabled or disabled, priority) and lives
in a small world of networks in reach, each with the key that gets into it. A selected or
enabled network connects at once if it is in reach, the key fits and, for a network that
does not announce its name, `scan_ssid` is set. Otherwise the state stays `SCANNING`.
Among several enabled networks in reach it takes the one with the highest priority.
"""

from __future__ import annotations

import socket
import threading
from dataclasses import dataclass, field
from pathlib import Path

from service.frame_service import known_networks
from service.frame_service.known_networks import Network


@dataclass
class Entry:
    """One network of the stand-in, its fields as they were set."""

    fields: dict[str, str] = field(default_factory=dict)
    enabled: bool = False

    @property
    def ssid(self) -> str:
        """Return the name (set as hex digits)."""
        return bytes.fromhex(self.fields.get("ssid", "")).decode("utf-8")


def printed(name: str) -> str:
    """Return a name the way wpa_supplicant prints it (printf_encode)."""
    text = ""
    for byte in name.encode():
        if chr(byte) in '"\\':
            text += "\\" + chr(byte)
        elif 32 <= byte < 127:  # noqa: PLR2004 - printable ASCII
            text += chr(byte)
        else:
            text += f"\\x{byte:02x}"
    return text


class FakeSupplicant:
    """wpa_supplicant on `wlan0` below `sockets`. `reach` names the networks in reach."""

    def __init__(self, sockets: Path) -> None:
        """Bind the control socket and start answering."""
        self.reach: dict[str, Network] = {}
        self.entries: dict[int, Entry] = {}
        self.current: int | None = None
        self.commands: list[str] = []
        self._next = 0
        self._lock = threading.Lock()
        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self._server.bind(str(sockets / "wlan0"))
        threading.Thread(target=self._serve, daemon=True).start()

    def close(self) -> None:
        """Stop answering."""
        self._server.close()

    def load(self, *networks: Network) -> None:
        """Start with these networks, enabled, as wifi_start would configure them."""
        priority = known_networks.priorities(list(networks))
        for network in networks:
            number = self._add()
            self.entries[number] = Entry(self._fields(network, priority[network.ssid]), True)
        self._choose()

    @staticmethod
    def _fields(network: Network, priority: int) -> dict[str, str]:
        fields = {"ssid": network.ssid.encode().hex(), "priority": str(priority)}
        if network.password:
            fields["psk"] = known_networks.key(network)
        else:
            fields["key_mgmt"] = "NONE"
        if network.hidden:
            fields["scan_ssid"] = "1"
        return fields

    def names(self) -> list[str]:
        """Return the names of its networks in the order of their numbers."""
        return [self.entries[number].ssid for number in sorted(self.entries)]

    def current_name(self) -> str | None:
        """Return the name of the network the connection is up with."""
        return None if self.current is None else self.entries[self.current].ssid

    def _serve(self) -> None:
        while True:
            try:
                data, sender = self._server.recvfrom(4096)
            except OSError:
                return  # closed at the end of the test
            command = data.decode()
            with self._lock:
                answer = self._answer(command.split(" "))
                self.commands.append(command)  # after its effect: a test waits for it
            try:
                self._server.sendto(b"<3>CTRL-EVENT-SCAN-STARTED ", sender)
                self._server.sendto(answer.encode(), sender)
            except OSError:
                return  # closed at the end of the test

    def _answer(self, words: list[str]) -> str:
        name, arguments = words[0], words[1:]
        handlers = {
            "LIST_NETWORKS": self._list,
            "ADD_NETWORK": lambda: f"{self._add()}\n",
            "SET_NETWORK": lambda: self._set(*arguments),
            "SELECT_NETWORK": lambda: self._select(arguments[0]),
            "ENABLE_NETWORK": lambda: self._enable(arguments[0]),
            "REMOVE_NETWORK": lambda: self._remove(arguments[0]),
            "STATUS": self._status,
        }
        handler = handlers.get(name)
        return handler() if handler else "UNKNOWN COMMAND\n"

    def _list(self) -> str:
        lines = ["network id / ssid / bssid / flags"]
        for number in sorted(self.entries):
            entry = self.entries[number]
            flag = "[CURRENT]" if number == self.current else "" if entry.enabled else "[DISABLED]"
            lines.append(f"{number}\t{printed(entry.ssid)}\tany\t{flag}")
        return "\n".join(lines) + "\n"

    def _add(self) -> int:
        number = self._next
        self._next += 1
        self.entries[number] = Entry()
        return number

    def _set(self, number: str, name: str, value: str) -> str:
        entry = self.entries.get(int(number))
        if entry is None or (name == "psk" and len(value) != 64):  # noqa: PLR2004 - hex key
            return "FAIL\n"
        entry.fields[name] = value
        return "OK\n"

    def _select(self, number: str) -> str:
        if int(number) not in self.entries:
            return "FAIL\n"
        for other, entry in self.entries.items():
            entry.enabled = other == int(number)
        self.current = None
        self._choose()
        return "OK\n"

    def _enable(self, which: str) -> str:
        for number, entry in self.entries.items():
            entry.enabled = entry.enabled or which in ("all", str(number))
        self._choose()
        return "OK\n"

    def _remove(self, number: str) -> str:
        if self.entries.pop(int(number), None) is None:
            return "FAIL\n"
        if self.current == int(number):
            self.current = None
        self._choose()
        return "OK\n"

    def _status(self) -> str:
        if self.current is None:
            return "wpa_state=SCANNING\n"
        name = printed(self.entries[self.current].ssid)
        return f"bssid=02:00:00:00:00:01\nid={self.current}\nssid={name}\nwpa_state=COMPLETED\n"

    def _gets_in(self, entry: Entry) -> bool:
        world = self.reach.get(entry.ssid)
        if world is None or (world.hidden and entry.fields.get("scan_ssid") != "1"):
            return False
        if world.password:
            return entry.fields.get("psk") == known_networks.key(world)
        return entry.fields.get("key_mgmt") == "NONE"

    def _choose(self) -> None:
        """Keep a connection that is up. Without one, take the best enabled network in reach."""
        if self.current is not None and self.entries[self.current].enabled:
            return
        candidates = [n for n, e in self.entries.items() if e.enabled and self._gets_in(e)]
        priority = {n: int(self.entries[n].fields.get("priority", "0")) for n in candidates}
        self.current = max(candidates, key=lambda n: priority[n], default=None)
