"""The last step, after the owner has checked the device in the new state: the old one goes.

Removed: the old units and their drop-ins, scripts, program, shared files, the old data
directories (only names: the files live on in the copy), the line of fstab for the old
display user's home in memory and that folder, the old mount point of the card, the old
users, and at the end the migration's own things. The backups the owner made by hand
(`/root/sicherung-*`) only when asked. Partition names, the device lines of fstab and the
entries of the boot loader are not touched. From the first step on there is no way back.
An interrupted cleanup is simply run again.
"""

from __future__ import annotations

import os

from . import accounts, layout, survey, system, units
from .host import Host, MigrationError

FSTAB = "/etc/fstab"
MIN_FSTAB_FIELDS = 2


def leftovers(host: Host) -> list[str]:
    """Return what of the old state is still on the device (paths), in the order of removal."""
    patterns = (*layout.OLD_LEFTOVERS, *layout.OLD_SWITCHED)
    found = []
    for pattern in patterns:
        found += sorted("/" + str(p.relative_to(host.root)) for p in host.root.glob(pattern[1:]))
    found += [old for old, _ in layout.DATA_TREES if host.path(old).exists()]
    found += [path for path in (layout.OLD_CARD, layout.OLD_HOME) if host.path(path).exists()]
    return found


def backups(host: Host) -> list[str]:
    """Return the folders of backups the owner made on the device."""
    return sorted("/" + str(p.relative_to(host.root)) for p in host.root.glob(layout.BACKUPS[1:]))


def _forget_old_home(host: Host) -> None:
    """Remove the line of fstab that put the old display user's home into memory, and the folder."""
    try:
        lines = host.path(FSTAB).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    kept = [line for line in lines if not _mounts(line, layout.OLD_HOME)]
    if kept != lines:
        host.write(FSTAB, "\n".join(kept) + "\n")
    if os.path.ismount(host.path(layout.OLD_HOME)):
        host.run("umount", str(host.path(layout.OLD_HOME)))
    host.remove_tree(layout.OLD_HOME)


def _mounts(line: str, mount_point: str) -> bool:
    fields = line.split()
    return len(fields) >= MIN_FSTAB_FIELDS and not line.startswith("#") and fields[1] == mount_point


def _remove_old_mount_point(host: Host) -> None:
    path = host.path(layout.OLD_CARD)
    if not path.is_dir() or os.path.ismount(path):
        return
    if any(path.iterdir()):
        print(f"note: {layout.OLD_CARD} is not empty and stays")
        return
    host.change(f"remove {layout.OLD_CARD}/", path.rmdir)


def _check_ready(host: Host, found: survey.Survey) -> None:
    if found.phase not in (survey.NEW, survey.CLEANING):
        raise MigrationError(f"cleanup is not possible now: the device is {found.phase}")
    if host.live and found.phase == survey.NEW and not system.is_active(host, layout.NEW_SERVICE):
        raise MigrationError(
            f"{layout.NEW_SERVICE} does not run: restart the device and check it before the cleanup"
        )


def cleanup(host: Host, remove_backups: bool) -> None:
    """Remove the old state for good."""
    found = survey.survey(host)
    if found.phase == survey.FRESH:
        if (remove_backups and backups(host)) or _own_things(host):
            with system.stopped(host, layout.NEW_RUNNING), system.writable(host):
                _remove_backups(host, remove_backups)
                _remove_own_things(host)
        print("nothing of the old state is left")
        return
    _check_ready(host, found)
    # The new state runs (_check_ready). It is stopped while the cleanup writes, as prepare
    # stops the old one, and started again afterwards.
    with system.stopped(host, layout.NEW_RUNNING), system.writable(host):
        if not host.path(layout.CLEANING).exists():
            host.write(layout.CLEANING, "the old state is being removed\n")
        units.disable(host, tuple(layout.UNIT_SUCCESSORS))
        for path in leftovers(host):
            if path not in (layout.OLD_CARD, layout.OLD_HOME):
                host.remove_tree(path)
        system.reload(host)
        _forget_old_home(host)
        _remove_old_mount_point(host)
        accounts.remove(host, layout.USER_SUCCESSORS)
        _remove_backups(host, remove_backups)
        _remove_own_things(host)
    print("the old state is removed, the migration is complete")


def _own_things(host: Host) -> list[str]:
    """Return what of the migration itself is on the device, in the order of removal.

    A link that still enables the resume unit (a switch cut off just before its last step) goes
    with the unit: left behind, it would point to nothing.
    """
    links = [link.path() for link in units.enabled(host, (layout.RESUME_UNIT,))]
    own = (layout.STATE, *links, f"{layout.SYSTEM_UNITS}/{layout.RESUME_UNIT}")
    own += (layout.INSTALLED_TOOL,)
    return [path for path in own if host.path(path).is_symlink() or host.path(path).exists()]


def _remove_own_things(host: Host) -> None:
    """Remove the migration's state, its unit and last the tool, which can still finish this.

    Cut off before the tool goes, the device is fresh, and the tool's cleanup removes the rest.
    """
    for path in _own_things(host):
        host.remove_tree(path)


def _remove_backups(host: Host, wanted: bool) -> None:
    for path in backups(host):
        if wanted:
            host.remove_tree(path)
        else:
            print(f"kept: {path} (cleanup --remove-backups removes it)")


def describe(host: Host) -> list[str]:
    """Return what a cleanup would remove, one line each."""
    lines = [f"remove {path}" for path in leftovers(host)]
    lines += [
        f"remove user {name}" for name in layout.USER_SUCCESSORS if name in accounts.users(host)
    ]
    lines += [f"keep {path} (removed only with --remove-backups)" for path in backups(host)]
    return [*lines, f"remove {layout.STATE} and {layout.INSTALLED_TOOL}"]
