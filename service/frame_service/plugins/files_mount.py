"""The directory of files of one plugin as a file system of its own, bounded by the kernel.

The limit of `files_limit.py` is counted by the service: every quarter second while a data
part runs, and not at all while the executor is busy answering its broker (a slow name lookup
takes seconds). On the device each directory of files is therefore a tmpfs of its own with a
fixed size and a fixed number of entries: the kernel refuses the write that would go beyond
(`ENOSPC`), whatever the service is doing at that moment.

The file system is a little larger than the limit, so that a data part which keeps to the
limit never meets its end (a file takes whole pages, 500 small files up to 2 MB more than
they hold), and one that goes beyond is still seen by the count, stopped and tidied up as
before. It is mounted for the whole device, not inside the namespace of the data part: the
service delivers the files from the same place, and the starter binds it back like any
directory (`frame_runner.confinement`). It stays until the device restarts.
"""

from __future__ import annotations

import ctypes
import os
import threading
from pathlib import Path

from .. import journal
from .files_limit import FILES_LIMIT_BYTES, FILES_LIMIT_COUNT, remove_files

# Room beyond the limit that the count of the service still sees (see above).
SPARE_BYTES = 4 * 1024 * 1024
SPARE_ENTRIES = 12  # one of them is the directory itself
MS_NOSUID, MS_NODEV, MS_NOEXEC = 2, 4, 8
SOURCE = b"aludra-plugin-files"  # the name `findmnt` shows
_refused: set[Path] = set()  # directories the kernel would not mount on: tried once only
# Looking whether a directory is mounted and mounting it are one step: a fetch and a search of
# one plugin may prepare its directory at the same moment, and two mounts would lie on top of
# each other, the lower one out of reach with what the first run stored there.
_mounting = threading.Lock()


def options(uid: int, gid: int) -> str:
    """Return the options of the tmpfs of one plugin, which belongs to the plugin user."""
    size, entries = FILES_LIMIT_BYTES + SPARE_BYTES, FILES_LIMIT_COUNT + SPARE_ENTRIES
    return f"size={size},nr_inodes={entries},mode=0755,uid={uid},gid={gid}"


def mount_bounded(directory: Path, uid: int, gid: int) -> bool:
    """Make `directory` a bounded file system of its own (root on Linux). False if refused.

    Nothing happens if it is one already. What lay in the plain directory is removed first: it
    would stay in memory beneath the mount, out of reach. A refusal is named in the journal and
    not tried again while the service runs: the directory is then used as it is, with what the
    data part stores there from now on, and the count of the service is its only limit.
    """
    with _mounting:
        return _mount_once(directory, uid, gid)


def _mount_once(directory: Path, uid: int, gid: int) -> bool:
    if directory.is_mount():
        return True
    if directory in _refused:
        return False
    remove_files(directory)
    directory.mkdir(parents=True, exist_ok=True)
    libc = ctypes.CDLL(None, use_errno=True)
    flags = ctypes.c_ulong(MS_NOSUID | MS_NODEV | MS_NOEXEC)
    target, data = os.fsencode(directory), options(uid, gid).encode()
    if libc.mount(SOURCE, target, b"tmpfs", flags, data) == 0:
        return True
    _refused.add(directory)
    reason = os.strerror(ctypes.get_errno())
    journal.log(f"plugin files: {directory.name} is not bounded by the kernel: {reason}")
    return False
