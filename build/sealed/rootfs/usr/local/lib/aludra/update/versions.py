"""Versions of the sealed system: which is newer, and which an update may no longer have.

No step back (docs/updates.md): an update of the project is never older than the lowest
version it may have, the floor. The floor is the highest of
- the highest version of the project this device has run healthy (update/highest-version,
  update/health.py raises it),
- the version of the running system, if its build named one (SYSTEM_VERSION of build/run.sh),
- the lowest version the channel still offers (`min_version`, update/channel-minimum,
  update/check.py raises it).
The first two are what is installed: the channel offers nothing that is not newer. After a reset
of the data area the channel and the running system set the floor again.
A version that failed on this device (update/failed-versions, update/health.py) is not taken
again either. Both apply to bundles of the project only: one signed under an own certificate
(the developer option) may be any version.

Versions are compared as Debian compares the upstream part of a package version: digits as
numbers, letters before other signs, `~` before everything, even the end (1.3~beta1 < 1.3).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

UPDATE = Path("/srv/aludra/update")
SYSTEM_VERSION = Path("/usr/local/share/aludra/system-version")
# What the data area notes: the highest version of the project that ran healthy here, the lowest
# the channel still offers, the versions that failed here
INSTALLED = "highest-version"
MINIMUM = "channel-minimum"
FAILED = "failed-versions"
# What build/bundle.sh lets a version be
VALID = re.compile(r"[0-9A-Za-z.+~-]{1,64}")
DIGITS = "0123456789"


def valid(version: str) -> bool:
    """Tell whether a text is a version as build/bundle.sh makes them."""
    return VALID.fullmatch(version) is not None


def _digit(sign: str) -> bool:
    return sign != "" and sign in DIGITS


def _order(sign: str) -> int:
    """Return the weight of a sign outside a number (dpkg's order())."""
    if sign == "" or _digit(sign):
        return 0
    if sign.isalpha():
        return ord(sign)
    if sign == "~":
        return -1
    return ord(sign) + 256


def compare(first: str, second: str) -> int:
    """Return <0, 0 or >0 as the first version is older than, as old as or newer than the second."""
    a, b = (first, second)
    i = j = 0
    while i < len(a) or j < len(b):
        while (i < len(a) and not _digit(a[i])) or (j < len(b) and not _digit(b[j])):
            left, right = _order(a[i : i + 1]), _order(b[j : j + 1])
            if left != right:
                return left - right
            i, j = i + 1, j + 1
        while a[i : i + 1] == "0":
            i += 1
        while b[j : j + 1] == "0":
            j += 1
        difference = 0
        while _digit(a[i : i + 1]) and _digit(b[j : j + 1]):
            difference = difference or ord(a[i]) - ord(b[j])
            i, j = i + 1, j + 1
        if _digit(a[i : i + 1]):
            return 1
        if _digit(b[j : j + 1]):
            return -1
        if difference:
            return difference
    return 0


def highest(*versions: str) -> str:
    """Return the newest of the valid versions given, '' without one."""
    best = ""
    for version in versions:
        if valid(version) and (not best or compare(version, best) > 0):
            best = version
    return best


def _first_line(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip().split("\n")[0].strip()
    except (OSError, UnicodeDecodeError, IndexError):
        return ""


def installed(update: Path | None = None, system: Path | None = None) -> str:
    """Return the highest version of the project known to have run here, '' without one."""
    noted = _first_line((update or UPDATE) / INSTALLED)
    return highest(noted, _first_line(system or SYSTEM_VERSION))


def floor(update: Path | None = None, system: Path | None = None) -> str:
    """Return the lowest version an update of the project may have, '' while there is none."""
    return highest(installed(update, system), _first_line((update or UPDATE) / MINIMUM))


def raise_noted(name: str, version: str, update: Path | None = None) -> bool:
    """Note a version in update/<name> if it is higher than the one noted. Return whether it was."""
    folder = update or UPDATE
    noted = _first_line(folder / name)
    if not valid(version) or (valid(noted) and compare(version, noted) <= 0):
        return False
    folder.mkdir(parents=True, exist_ok=True)
    fresh = folder / (name + ".new")
    with fresh.open("w", encoding="utf-8") as file:
        file.write(version + "\n")
        file.flush()
        os.fsync(file.fileno())
    fresh.replace(folder / name)
    return True


def failed(version: str, update: Path | None = None) -> bool:
    """Tell whether this version failed on this device before."""
    try:
        lines = ((update or UPDATE) / FAILED).read_text(encoding="utf-8").split("\n")
    except (OSError, UnicodeDecodeError):
        return False
    return version in (line.strip() for line in lines)
