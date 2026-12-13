"""Whether the system partition has room for prepare: checked by `check` and again by prepare.

What prepare puts on the partition: the program trees twice for a moment (built aside, then
swapped), the single files, a folder for every folder of the data, a copy of every data file
that belongs to an old user (the others are hard links and take no room), and what the import
and the journal of the work write.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import accounts, bundle, layout
from .host import Host

SPARE_BYTES = 64 * 1024 * 1024  # for the import's new files and the journal of the work
DIRECTORY_BYTES = 4096
SPARE_NODES = 1000


@dataclass
class Counted:
    """The old data directories: files, folders, files of old users and their bytes."""

    files: int = 0
    folders: int = 0
    owned: int = 0
    owned_bytes: int = 0


def counted(host: Host) -> Counted:
    """Count the old data directories."""
    found = Counted()
    # By the old users alone: their successors are added by prepare, after this was asked.
    old_ids, old_groups = accounts.old_ids(host)
    for old, _ in layout.DATA_TREES:
        for folder, subfolders, names in os.walk(host.path(old)):
            found.folders += len(subfolders)
            found.files += len(names)
            for name in names:
                status = Path(folder, name).lstat()
                if status.st_uid in old_ids or status.st_gid in old_groups:
                    found.owned += 1
                    found.owned_bytes += status.st_size
    return found


def problems(host: Host, files: bundle.Bundle) -> list[str]:
    """Return a problem if the system partition has too little room for prepare."""
    data = counted(host)
    size = sum(files.source(path).stat().st_size for path in files.files)
    needed = 2 * size + data.folders * DIRECTORY_BYTES + data.owned_bytes + SPARE_BYTES
    nodes = 2 * len(files.files) + data.files + data.folders + SPARE_NODES
    room = os.statvfs(host.root)
    free, free_nodes = room.f_bavail * room.f_frsize, room.f_favail
    found = []
    if free < needed:
        found.append(f"too little room: {free // 2**20} MB free, {needed // 2**20} MB needed")
    if free_nodes < nodes:
        found.append(f"too few free inodes: {free_nodes} free, {nodes} needed")
    print(
        f"room: {free // 2**20} MB and {free_nodes} inodes free, about {needed // 2**20} MB needed"
    )
    return found
