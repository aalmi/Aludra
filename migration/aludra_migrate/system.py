"""The running system: write protection, the units of the photo frame, systemd itself.

On the device the root file system is mounted read-only in normal operation (fstab). The
migration opens it for as long as it works and closes it again, also after a failure. What
runs the photo frame is stopped meanwhile: its service would otherwise write the data being
copied and close the system again while the migration still writes. Nothing here is done
while systemd does not run (`Host.live`), for instance in the tests of a bare root.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from . import busy
from .host import Host, MigrationError

MIN_FSTAB_FIELDS = 4


def root_is_protected(host: Host) -> bool:
    """Tell whether fstab mounts the root read-only (`aludra-write-protection on`)."""
    try:
        lines = host.path("/etc/fstab").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return False
    for line in lines:
        fields = line.split()
        if len(fields) >= MIN_FSTAB_FIELDS and not line.startswith("#") and fields[1] == "/":
            return "ro" in fields[3].split(",")
    return False


@contextmanager
def writable(host: Host) -> Iterator[None]:
    """Keep the root writable for the duration of the block.

    Only on the running system: a system mounted elsewhere (from a rescue stick) was mounted
    writable by whoever mounted it.
    """
    protected = host.live and root_is_protected(host)
    if protected:
        host.run("mount", "-o", "remount,rw", "/")
    try:
        yield
    finally:
        if protected:
            os.sync()
            if not host.ask("mount", "-o", "remount,ro", "/"):
                print(busy.explain(host.root.stat().st_dev))


def stop(host: Host, names: tuple[str, ...]) -> list[str]:
    """Stop those of the units that run. Return them.

    A stop that fails may have stopped some of them: all are started again before the failure
    is raised, so that the device goes on as it was.
    """
    if not host.live:
        return []
    running = [name for name in names if host.ask("systemctl", "is-active", "--quiet", name)]
    if running:
        try:
            host.run("systemctl", "stop", *running)
        except MigrationError:
            start(host, running)
            raise
    return running


def start(host: Host, names: list[str]) -> None:
    """Start the units again."""
    if host.live and names:
        host.run("systemctl", "start", *names)


@contextmanager
def stopped(host: Host, names: tuple[str, ...]) -> Iterator[None]:
    """Keep those of the units that run stopped for the duration of the block, also on failure.

    Entered before `writable`: a service of the photo frame closes the write-protected system
    a few seconds after its own writes, and when it stops.
    """
    running = stop(host, names)
    try:
        yield
    finally:
        start(host, running)


def reload(host: Host) -> None:
    """Let systemd read the unit files and the links that enable them again."""
    if host.live:
        host.run("systemctl", "daemon-reload")


def is_active(host: Host, name: str) -> bool:
    """Tell whether a unit runs now."""
    return host.live and host.ask("systemctl", "is-active", "--quiet", name)


def show_host_name(host: Host, name: str) -> None:
    """Make the running system use the host name now (/etc/hostname is written already)."""
    if host.live:
        host.run("hostnamectl", "hostname", name)
