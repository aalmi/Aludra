"""Starts the Wi-Fi: `python3 -m frame_service.system.wifi_start`, run by the Wi-Fi unit.

Waits for the interface, writes the configuration of wpa_supplicant into memory and becomes
wpa_supplicant. It is given every network the device knows (`secrets.json`,
`known_networks.py`), the most recently connected one with the highest priority, so that it
takes the best known network in reach by itself. A network named in the Wi-Fi file on the
photo card (`card_files.py`) that the device does not know comes last, unless it was forgotten
on the device and the file has not changed since. Without networks, or
with unusable ones, wpa_supplicant starts all the same: the display must be able to look
for networks, so that one can be chosen on the device. While it runs, the service changes
its networks over the control socket (`supplicant.py`) and keeps `secrets.json` in step.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

from .. import card_files, files, journal, known_networks, secret_store, settings
from ..known_networks import Network
from ..network_names import ssid_bytes
from ..paths import Paths

INTERFACES = Path("/sys/class/net")
# Chips on the SDIO bus need a moment after the start of the system.
WAIT_S = 30
CONFIGURATION_MODE = 0o600
COMMAND_TIMEOUT_S = 20


def interface(wait_s: int, sleep: Callable[[float], None] = time.sleep) -> str | None:
    """Return the name of the Wi-Fi interface, waiting up to `wait_s` seconds for it to appear."""
    for attempt in range(wait_s + 1):
        found = sorted(INTERFACES.glob("*/wireless"))
        if found:
            return found[0].parent.name
        if attempt < wait_s:
            sleep(1)
    return None


def networks(paths: Paths) -> list[Network]:
    """Return the known networks, most recent first, and last that of the card if it is new.

    The card's network is left out if it was forgotten on the device and the file has not
    changed since (`secret_store.CARD_FORGOTTEN`).
    """
    stored = secret_store.shaped(files.read_json_object(paths.secrets_file))
    known = known_networks.from_document(stored["wifi"])
    card = card_files.wifi_network(paths.card)
    forgotten = card is not None and card_files.wifi_mark(card) == (
        secret_store.forgotten_card_network(stored)
    )
    if card and not forgotten and not known_networks.find(known, card.ssid):
        known.append(card)
    return known


def country(paths: Paths) -> str:
    """Return the country whose radio rules apply: the one set for the frame."""
    stored = settings.stored_core(paths.settings_file)
    return str(stored.get("country", settings.defaults(0)["country"]))


def network_block(network: Network, priority: int) -> str:
    """Return the `network` section for a network wpa_supplicant can use (`usable`).

    The name is written as hex digits: whatever characters it contains, it cannot break the
    file. Only the derived key stands in it, never the password.
    """
    lines = [f"ssid={ssid_bytes(network.ssid).hex()}"]
    lines.append(f"psk={known_networks.key(network)}" if network.password else "key_mgmt=NONE")
    if network.hidden:
        lines.append("scan_ssid=1")  # it does not announce its name: ask for it by name
    lines.append(f"priority={priority}")
    return "network={\n" + "".join(f"\t{line}\n" for line in lines) + "}\n"


def configuration(paths: Paths) -> str:
    """Return the configuration of wpa_supplicant for the networks found."""
    text = f"ctrl_interface={paths.wpa_sockets}\ncountry={country(paths)}\n"
    found = networks(paths)
    priority = known_networks.priorities(found)
    for network in found:
        if known_networks.usable(network):
            text += network_block(network, priority[network.ssid])
        else:
            # Left out, so that the others and the search on the device still work.
            journal.log(f"Wi-Fi: the password for {network.ssid!r} cannot be a Wi-Fi password")
    return text


def _quietly(*command: str) -> None:
    """Run a helper whose failure does not stop the start (it is reported)."""
    if not shutil.which(command[0]):
        return
    try:
        subprocess.run(command, capture_output=True, timeout=COMMAND_TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        journal.note(f"Wi-Fi: {command[0]}", error)


def main(execute: Callable[[str, list[str]], object] = os.execvp) -> int:
    """Prepare the interface and become wpa_supplicant. Returns only if there is no interface."""
    paths = Paths.from_environment()
    name = interface(WAIT_S)
    if name is None:
        journal.log("Wi-Fi: no interface found")
        return 0
    target = paths.run / "wpa.conf"
    files.write_atomic(target, configuration(paths), CONFIGURATION_MODE)
    _quietly("rfkill", "unblock", "wifi")
    _quietly("ip", "link", "set", name, "up")
    execute("wpa_supplicant", ["wpa_supplicant", "-i", name, "-c", str(target)])
    return 1  # only reached if the replacement of the process did not happen


if __name__ == "__main__":
    sys.exit(main())
