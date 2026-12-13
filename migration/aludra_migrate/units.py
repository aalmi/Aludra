"""Which units start at boot, and switching them, the way `systemctl enable` does it.

A unit is enabled when a link to its file lies in `<target>.wants/` below /etc/systemd/system.
systemd reads these links once when it boots and starts what they name. The migration makes
and removes these links itself instead of calling `systemctl enable`: each link is one atomic
step, it works while the device boots (when the resume unit runs) and without systemd at all
in the tests. The units of the project name their targets in `[Install]` with `WantedBy=`
only (no `Also=`, `Alias=` or `RequiredBy=`), which is all this understands.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass

from . import layout
from .host import Host, MigrationError

WANTS = ".wants"


@dataclass(frozen=True)
class Link:
    """One enabled unit: the folder of the link, the name of the unit and where it points."""

    folder: str
    unit: str
    target: str

    def path(self) -> str:
        """Return the path of the link on the device."""
        return f"{layout.SYSTEM_UNITS}/{self.folder}/{self.unit}"

    def unit_file(self) -> str:
        """Return the file the link points to on the device, also for a relative link."""
        if self.target.startswith("/"):
            return self.target
        return posixpath.normpath(f"{layout.SYSTEM_UNITS}/{self.folder}/{self.target}")


def enabled(host: Host, names: tuple[str, ...]) -> list[Link]:
    """Return the links that enable one of the units named."""
    base = host.path(layout.SYSTEM_UNITS)
    found = []
    folders = sorted(base.glob(f"*{WANTS}")) if base.is_dir() else []
    for folder in folders:
        for name in names:
            link = folder / name
            if link.is_symlink():
                found.append(Link(folder.name, name, str(link.readlink())))
    return found


def wanted_by(host: Host, unit: str) -> list[str]:
    """Return the targets in the `[Install]` section of a unit file of the device."""
    path = host.path(f"{layout.SYSTEM_UNITS}/{unit}")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise MigrationError(f"the unit {unit} cannot be read: {error}") from error
    section, targets = "", []
    for line in (raw.strip() for raw in lines):
        if line.startswith("["):
            section = line
        elif section == "[Install]" and line.startswith("WantedBy="):
            targets += line.removeprefix("WantedBy=").split()
    if not targets:
        raise MigrationError(f"the unit {unit} names no target to be enabled for")
    return targets


def enable(host: Host, unit: str) -> None:
    """Enable a unit whose file lies in /etc/systemd/system."""
    for target in wanted_by(host, unit):
        link = Link(target + WANTS, unit, f"{layout.SYSTEM_UNITS}/{unit}")
        host.link(link.path(), link.target)


def disable(host: Host, names: tuple[str, ...]) -> None:
    """Remove every link that enables one of the units named."""
    for link in enabled(host, names):
        host.remove(link.path())


def restore(host: Host, links: list[Link]) -> None:
    """Put the links back as they were."""
    for link in links:
        host.link(link.path(), link.target)
