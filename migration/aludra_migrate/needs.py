"""What the new state needs from the system and the bundle does not bring: packages of Debian.

The bundle holds the program, the display and the units. Qt with its QML modules and ffmpeg
come from packages, which an image installs and the migration does not: a device of main
before the rename has them, one of the first version (a browser as display) need not. `check`
and `prepare` look before anything changes. After `commit` a missing library would be a
screen that stays dark, and a missing ffmpeg photos that are never shown.

Only looked at, nothing is installed: which packages a device gets is for its owner to decide.
"""

from __future__ import annotations

import os
import subprocess

from . import bundle
from .host import Host

# The converter of the photos and the program that tells how a HEIC picture is laid out.
COMMANDS = ("ffmpeg", "ffprobe")
SEARCHED = ("/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin")
DISPLAY = "usr/local/lib/aludra/display/aludra-display"
# The modules of Debian in build/qml-modules.txt (tests/system/test_migration_needs.py compares).
QML_IMPORTS = "/usr/lib/x86_64-linux-gnu/qt6/qml"
QML_MODULES = (
    "QtQml",
    "QtQml/Models",
    "QtQml/WorkerScript",
    "QtQuick",
    "QtQuick/Shapes",
    "QtQuick/Window",
)
LDD_TIMEOUT_S = 30
NOT_FOUND = "=> not found"


def _missing_commands(host: Host) -> list[str]:
    def present(name: str) -> bool:
        return any(os.access(host.path(f"{folder}/{name}"), os.X_OK) for folder in SEARCHED)

    return [name for name in COMMANDS if not present(name)]


def _missing_modules(host: Host) -> list[str]:
    def present(module: str) -> bool:
        return host.path(f"{QML_IMPORTS}/{module}/qmldir").is_file()

    missing = [module for module in QML_MODULES if not present(module)]
    return [f"QML module {module.replace('/', '.')}" for module in missing]


def missing_libraries(said: str) -> list[str]:
    """Return the libraries `ldd` reports as not found, each once, in its order."""
    names = [line.split()[0] for line in said.splitlines() if NOT_FOUND in line and line.split()]
    return list(dict.fromkeys(names))


def _missing_libraries(host: Host, files: bundle.Bundle) -> list[str]:
    """Ask the loader of the running system which libraries the display would lack.

    Only on the running device: for a system mounted elsewhere (`--root`) the loader of the
    stick would answer. What cannot be asked is said and is no problem by itself.
    """
    display = files.source(DISPLAY)
    if not host.live or not display.is_file():
        print("note: the libraries of the display are not looked at (not the running system)")
        return []
    try:
        done = subprocess.run(
            ["ldd", str(display)],
            capture_output=True,
            text=True,
            timeout=LDD_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        print(f"note: the libraries of the display could not be looked at: {error}")
        return []
    missing = missing_libraries(done.stdout)
    if done.returncode != 0 and not missing:
        said = (done.stderr.strip() or done.stdout.strip())[-200:]
        print(f"note: the libraries of the display could not be looked at: {said}")
    return [f"{name} (library of the display)" for name in missing]


def problems(host: Host, files: bundle.Bundle) -> list[str]:
    """Return a problem if the system lacks something the new state cannot run without."""
    missing = _missing_commands(host) + _missing_libraries(host, files) + _missing_modules(host)
    if not missing:
        print("needed from the system: all there (ffmpeg, the libraries and modules of Qt)")
        return []
    return [f"the system lacks what the new state needs: {', '.join(missing)}"]
