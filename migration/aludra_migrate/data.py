"""The data of the new state: a copy of the old directories made of hard links, then imported.

`/etc/fotorahmen` and `/srv/fotorahmen` are copied to `/etc/aludra` and `/srv/aludra` the
way `cp -al` does it: every directory is new, every file is a second name for the same file.
That takes no room for the photos and the image cache and is fast. The import of the service
(`frame_service.legacy_import`) then brings the copy into the layout of today. It never
modifies a file in place, so the old directories stay exactly as they were.

The pitfall of a hard link: owner, mode and times belong to the file, not to the name. A
`chown` in the copy would change the original. A file that belongs to a user of the old
state (who goes at the cleanup) is therefore copied instead of linked, and only the copy
gets the user that takes the old one's place. The same holds for a `chmod`: the new service
therefore never changes a file in place, and the fingerprint below does not look at the mode
or the owner of a file, which the copy shares with the original anyway.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from . import accounts, layout
from .host import Host, MigrationError, sync_directory

Ids = tuple[dict[int, int], dict[int, int]]  # old -> new user ids, old -> new group ids
IMPORT = ("python3", "-B", "-m", "frame_service.legacy_import")
FORMAT = "2:"  # of the fingerprint: mode and owner of a file no longer count
CLOSED, CLOSED_MODE, MODE_BEFORE = ("settings.json",), 0o600, 0o644


@dataclass
class Copied:
    """What a copy did: files (and links) linked, files copied for a new owner."""

    linked: int = 0
    copied: int = 0


def _entry(base: Path, path: Path, closed: tuple[Path, ...] = ()) -> str:
    """Return what identified one entry of a data tree up to the first format (see `unchanged`).

    A file in `closed` is described with the mode it had before the new service closed it.
    """
    status = path.lstat()
    mode = status.st_mode
    if path in closed and stat.S_IMODE(mode) == CLOSED_MODE:
        mode = stat.S_IFMT(mode) | MODE_BEFORE
    described = (path.relative_to(base), mode, status.st_uid, status.st_gid)
    if stat.S_ISDIR(status.st_mode):
        return f"{described}\n"
    link = str(path.readlink()) if stat.S_ISLNK(status.st_mode) else ""
    return f"{described}{(status.st_ino, status.st_size, status.st_mtime_ns)}{link}\n"


def _entry_by_content(base: Path, path: Path) -> str:
    """Return what identifies one entry of a data tree (a folder by name, mode and owner)."""
    status = path.lstat()
    name = path.relative_to(base)
    if stat.S_ISDIR(status.st_mode):
        return f"{(name, status.st_mode, status.st_uid, status.st_gid)}\n"
    link = str(path.readlink()) if stat.S_ISLNK(status.st_mode) else ""
    written = (status.st_ino, status.st_size, status.st_mtime_ns)
    return f"{(name, stat.S_IFMT(status.st_mode))}{written}{link}\n"


def _digest(host: Host, entry: Callable[[Path, Path], str]) -> str:
    digest = hashlib.sha256()
    for old, _ in layout.DATA_TREES:
        base = host.path(old)
        for folder, subfolders, names in os.walk(base):
            subfolders.sort()
            for name in sorted([*subfolders, *names]):
                digest.update(entry(base, Path(folder, name)).encode())
    return digest.hexdigest()


def fingerprint(host: Host) -> str:
    """Return a value that changes whenever a file in the old data directories changes.

    Every write of the service makes a new file (new inode) or changes size and time, and a
    file that comes or goes is listed or not. Left out: the count of links and the change
    time, which the copy alters, and the times of folders, which follow their entries. Left
    out too: mode and owner of a file. They belong to the file, so a hard link of the copy has
    them as well, and a `chmod` through the copy must not count as a change of the old state:
    commit after a rollback would copy the old data again over what the new state had stored.
    """
    return FORMAT + _digest(host, _entry_by_content)


def unchanged(host: Host, recorded: str) -> bool:
    """Tell whether the old data directories are as they were when `recorded` was taken.

    A record of the first format (written by prepare up to 29.11.2026) counted the mode of
    every file. The service of that time closed `settings.json` in place at its first start
    (mode 0600), through the hard link also in the old directory. Such a record therefore
    also holds if that one file is taken with the mode an old state left it in.
    """
    if recorded.startswith(FORMAT):
        return recorded == fingerprint(host)
    closed = tuple(host.path(old) / name for old, _ in layout.DATA_TREES for name in CLOSED)
    return recorded in (_digest(host, _entry), _digest(host, partial(_entry, closed=closed)))


def _copy_entry(source: Path, target: Path, ids: Ids) -> bool:
    """Link or copy one file or link. Return True if it was copied for a new owner."""
    status = source.lstat()
    users, groups = ids
    if stat.S_ISLNK(status.st_mode):
        target.symlink_to(source.readlink())
        return False
    if not stat.S_ISREG(status.st_mode):
        raise MigrationError(f"{source} is neither a file, a link nor a directory")
    if status.st_uid not in users and status.st_gid not in groups:
        os.link(source, target)
        return False
    shutil.copy2(source, target)
    os.chown(
        target, users.get(status.st_uid, status.st_uid), groups.get(status.st_gid, status.st_gid)
    )
    return True


def _copy_directory(source: Path, target: Path, ids: Ids) -> None:
    """Create `target` with the mode and the (mapped) owner of `source`. Times come last."""
    status = source.lstat()
    users, groups = ids
    target.mkdir()
    owner = (users.get(status.st_uid, status.st_uid), groups.get(status.st_gid, status.st_gid))
    made = target.lstat()
    if owner != (made.st_uid, made.st_gid):
        os.chown(target, *owner)
    target.chmod(stat.S_IMODE(status.st_mode))


def _copy_folder(
    folder: Path, target: Path, entries: tuple[list[str], list[str]], ids: Ids, copied: Copied
) -> None:
    """Copy the entries of one folder of the tree. Its subfolders follow in the walk."""
    subfolders, names = entries
    for name in sorted(subfolders):
        if (folder / name).is_symlink():  # a link to a folder: os.walk does not enter it
            (target / name).symlink_to((folder / name).readlink())
        else:
            _copy_directory(folder / name, target / name, ids)
    for name in sorted(names):
        if _copy_entry(folder / name, target / name, ids):
            copied.copied += 1
        else:
            copied.linked += 1


def link_copy(source: Path, target: Path, ids: Ids) -> Copied:
    """Copy the tree `source` to `target` (which must not exist) as hard links.

    `ids` maps user and group ids of the old users to those of the new ones.
    """
    copied = Copied()
    _copy_directory(source, target, ids)
    for folder, subfolders, names in os.walk(source):
        here = target / Path(folder).relative_to(source)
        _copy_folder(Path(folder), here, (subfolders, names), ids, copied)
    # Last, from the bottom up: creating entries changes the time of their folder.
    for folder, _, _ in os.walk(source, topdown=False):
        status = Path(folder).lstat()
        times = (status.st_atime_ns, status.st_mtime_ns)
        os.utime(target / Path(folder).relative_to(source), ns=times)
    sync_directory(target.parent)
    return copied


def _import(host: Host) -> None:
    """Run the import of the new service on the copy (staged under its later name + suffix)."""
    named = {
        "--configuration": layout.NEW_CONFIGURATION + layout.STAGING,
        "--data": layout.NEW_DATA + layout.STAGING,
        "--card": layout.OLD_CARD,  # still mounted there by the old state
        "--plugins": layout.NEW_PLUGINS,
    }
    arguments = [part for option, path in named.items() for part in (option, str(host.path(path)))]
    # Only the named directories count: no ALUDRA_* variable of a test or a shell may redirect.
    environment = {k: v for k, v in os.environ.items() if not k.startswith("ALUDRA_")}
    environment["PYTHONPATH"] = str(host.path(layout.NEW_SERVICE_PACKAGE))
    print(host.run(*IMPORT, *arguments, environment=environment).strip())


def build(host: Host) -> Copied:
    """Make the new data directories from the old ones, imported. The old stay untouched.

    The copy is made under a passing name and takes its place only when it is complete. An
    earlier copy is replaced. Safe to interrupt at any point and to repeat.
    """
    for _, new in layout.DATA_TREES:
        host.remove_tree(new + layout.STAGING)
        host.remove_tree(new + layout.ASIDE)
    ids = accounts.successors(host)
    total = Copied()
    for old, new in layout.DATA_TREES:
        if not host.path(old).is_dir():
            raise MigrationError(f"{old} is missing")
        source, staged = host.path(old), host.path(new + layout.STAGING)
        done = host.change(f"copy {old} -> {new}", partial(link_copy, source, staged, ids))
        total.linked += done.linked
        total.copied += done.copied
    _import(host)
    for _, new in layout.DATA_TREES:
        if host.path(new).exists():
            host.rename(new, new + layout.ASIDE)
        host.rename(new + layout.STAGING, new)
        host.remove_tree(new + layout.ASIDE)
    return total
