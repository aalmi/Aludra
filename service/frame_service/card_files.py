"""The files a user puts on the photo card to tell the frame something.

Each one starts with the name of the frame, so that it stands out among photos. The names
of the first version are still accepted where one is listed. Only the Wi-Fi file is read
by the service package. The others are named here so that there is one list of them
(the scripts of the device look for the install trigger and the diagnosis trigger,
and `docs/getting-started.md` describes them all).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path

from . import journal
from .known_networks import Network

# New name first, then the name of the first version.
WIFI = ("aludra-wifi.txt", "wlan.txt")
INSTALL = ("aludra-install.txt", "INSTALLIEREN.txt")
DIAGNOSIS = ("aludra-diagnosis.txt", "DIAGNOSE.txt")
# Written by the device.
INSTALLED = "aludra-installed.txt"
INSTALL_LOG = "aludra-install-log.txt"
DIAGNOSIS_REPORT = "aludra-diagnosis-report.txt"
# The move of a frame to the sealed system: aludra-backup
# announces its backup on the stick, and the user may let the installer erase a tablet that
# holds Aludra without one.
RESTORE = "aludra-restore.txt"
NO_BACKUP = "aludra-no-backup.txt"
# Keys of the Wi-Fi file. The first version called the password `passwort`. `hidden=yes`
# marks a network that does not announce its name.
PASSWORD_KEYS = ("password", "passwort")
HIDDEN_KEY, YES = "hidden", ("yes", "ja", "true", "1")
SIZE_LIMIT = 10_000


def read_key_value_file(path: Path) -> dict[str, str]:
    """Read a text file of `key=value` lines (`#` starts a comment). A missing file gives {}.

    Such files are written by hand, often on Windows: line ends of either kind, blanks
    around key and value, and a byte order mark are accepted.
    """
    try:
        with path.open(encoding="utf-8-sig", errors="replace") as file:
            text = file.read(SIZE_LIMIT)
    except OSError as error:
        journal.note(f"read {path.name}", error, missing_ok=True)
        return {}
    return parse_key_value(text)


def parse_key_value(text: str) -> dict[str, str]:
    """Return the values of a text of `key=value` lines (`#` starts a comment)."""
    values = {}
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def network_of(values: Mapping[str, str]) -> Network | None:
    """Return the network that the values of a Wi-Fi file name, None without a name."""
    if not values.get("ssid"):
        return None
    password = next((values[key] for key in PASSWORD_KEYS if values.get(key)), "")
    hidden = values.get(HIDDEN_KEY, "").lower() in YES
    return Network(values["ssid"], password, hidden)


def wifi_network(card: Path) -> Network | None:
    """Return the network of the Wi-Fi file on the card, None if there is none."""
    for name in WIFI:
        network = network_of(read_key_value_file(card / name))
        if network:
            return network
    return None


def wifi_mark(network: Network) -> str:
    """Return a mark of what a Wi-Fi file names, which changes with its name, password or `hidden`.

    A SHA-256 of these values: it tells a file that was forgotten (`secret_store.py`) from a
    changed one without keeping the password a second time.
    """
    named = json.dumps([network.ssid, network.password, network.hidden], ensure_ascii=False)
    return hashlib.sha256(named.encode()).hexdigest()
