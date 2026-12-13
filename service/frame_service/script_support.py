"""What the shell scripts of the device and of the image build ask the package.

Only the package knows how settings and credentials are stored. A script that needs one of
them asks here instead of reading a file itself: `python3 -m frame_service.script_support
<question>`.

    rotation                          how far the picture is turned (0, 90, 180 or 270)
    wifi-names                        the names of the known Wi-Fi networks, one per line,
                                      most recently connected first (nothing if none)
    store-wifi <folder> <directory>   add the network of the Wi-Fi file in <folder> (a photo
                                      card, the template of the builder) to the known
                                      networks in the `secrets.json` of the configuration
                                      <directory>, or update it there. The others stay.
                                      Status 3 if the folder has no such file
    starts                            the recorded starts, oldest first, one per line: time,
                                      battery, how the run before ended (diagnosis report)
"""

from __future__ import annotations

import dataclasses
import sys
import time
from pathlib import Path

from . import card_files, files, journal, known_networks, secret_store, settings
from .device import load_device
from .document_store import encoded
from .paths import Paths
from .system import boot_record

USAGE, NO_WIFI_FILE = 2, 3


def rotation(paths: Paths) -> int:
    """Return the rotation set for the frame. The one of the device description if none is."""
    stored = settings.stored_core(paths.settings_file)
    return int(stored.get("rotation", load_device(paths.devices).display.default_rotation))


def wifi_names(paths: Paths) -> list[str]:
    """Return the names of the known networks. The passwords stay where they are."""
    stored = secret_store.shaped(files.read_json_object(paths.secrets_file))
    return [network.ssid for network in known_networks.from_document(stored["wifi"])]


def store_wifi(paths: Paths, folder: Path) -> bool:
    """Add the network of the Wi-Fi file in `folder` to the known networks of `paths`.

    A known network of the same name gets the new password and keeps its last connection.
    The other networks and secrets stay. Returns False if the folder has no such file.
    """
    network = card_files.wifi_network(folder)
    if network is None:
        return False
    target = paths.secrets_file
    stored = files.read_json_document(target)
    if stored is None:
        kept = files.set_aside(target)  # a damaged file is not overwritten, but kept aside
        journal.log(f"{target.name} was damaged and is kept as {kept.name if kept else '-'}")
    secrets = secret_store.shaped(stored or {})
    known = known_networks.from_document(secrets["wifi"])
    before = known_networks.find(known, network.ssid)
    if before:
        network = network.connected_at(before.last_connected)
    secrets["wifi"] = known_networks.to_document(known_networks.remembered(known, network))
    target.parent.mkdir(parents=True, exist_ok=True)
    files.write_atomic(target, encoded(secrets), secret_store.FILE_MODE)
    return True


def start_lines(paths: Paths) -> list[str]:
    """Return the recorded starts as lines of the diagnosis report, oldest first."""
    lines = []
    for start in boot_record.read_starts(paths.data):
        at = time.strftime("%Y-%m-%d %H:%M:%S %z", time.localtime(start.at))
        battery = "-" if start.battery is None else f"{start.battery} %"
        lines.append(
            f"{at}  battery {battery}  before: {start.previous_end}  boot {start.boot[:8]}"
        )
    return lines


def main(arguments: list[str]) -> int:
    """Answer one question of a script on the standard output. Return the exit status."""
    paths = Paths.from_environment()
    if arguments == ["rotation"]:
        print(rotation(paths))
    elif arguments == ["wifi-names"]:
        for name in wifi_names(paths):
            print(name)
    elif arguments == ["starts"]:
        for line in start_lines(paths):
            print(line)
    elif len(arguments) == 3 and arguments[0] == "store-wifi":  # noqa: PLR2004 - two operands
        target = dataclasses.replace(paths, configuration=Path(arguments[2]))
        return 0 if store_wifi(target, Path(arguments[1])) else NO_WIFI_FILE
    else:
        print(__doc__, file=sys.stderr)
        return USAGE
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
