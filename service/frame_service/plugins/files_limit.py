"""How much a data part may store in its directory of files, which lies in memory (/run).

Checked while it runs (the executor stops it when it sees more) and after each run. The count
is not all there is: on the device the kernel bounds the directory as well (`files_mount.py`).
Directories count like files: an empty one costs the kernel memory as well. The walk goes
without recursion and only `DEPTH_MAX` levels deep, so that a data part cannot hide what it
stored below a deeper tree or make the count itself fail: whatever keeps the count from being
complete, except an entry that vanished while counting, counts as too much.
"""

from __future__ import annotations

import errno
import os
import stat
from pathlib import Path

from .. import journal

FILES_LIMIT_BYTES = 16 * 1024 * 1024
# Even empty files cost memory of the kernel. No plugin needs more than a few dozen.
FILES_LIMIT_COUNT = 500
# Levels of directories below the directory of files. No plugin needs more than two or three.
DEPTH_MAX = 16


class _TooMuchError(Exception):
    """The directory holds more than may be counted, or cannot be counted completely."""


def _entries(directory: str) -> list[os.DirEntry[str]]:
    """Return the entries of one directory. An empty list if it vanished meanwhile."""
    try:
        with os.scandir(directory) as entries:
            return list(entries)
    except FileNotFoundError:
        return []


def _size(entry: os.DirEntry[str]) -> int:
    try:
        return entry.stat(follow_symlinks=False).st_size
    except FileNotFoundError:
        return 0  # removed while counting: it holds nothing any more


def _walk(directory: Path) -> tuple[int, int]:
    """Return the number of entries (files, directories, links) below a directory and bytes.

    Raises:
        _TooMuchError: The tree is deeper than `DEPTH_MAX` or has more entries than may be.
        OSError: An entry cannot be read (other than one that vanished).
    """
    count = size = 0
    pending = [(str(directory), 0)]
    while pending:
        path, depth = pending.pop()
        for entry in _entries(path):
            count += 1
            if count > FILES_LIMIT_COUNT:
                raise _TooMuchError
            if entry.is_dir(follow_symlinks=False):
                if depth >= DEPTH_MAX:
                    raise _TooMuchError
                pending.append((entry.path, depth + 1))
            else:
                size += _size(entry)
    return count, size


def exceeds_limit(directory: Path) -> bool:
    """Tell whether a data part stored more files or bytes than it may."""
    if not directory.is_dir():
        return False  # nothing stored yet, or removed after an earlier run
    try:
        _count, size = _walk(directory)
    except _TooMuchError:
        return True
    except OSError as error:  # a name too long, no right to read: not counted is too much
        journal.note("plugin files", error)
        return True
    return size > FILES_LIMIT_BYTES


def _subdirectory(fd: int) -> str | None:
    """Return the name of a directory inside the open directory `fd`, after removing the rest."""
    for name in os.listdir(fd):
        if stat.S_ISDIR(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
            return name
        os.unlink(name, dir_fd=fd)
    return None


def _climb(fd: int, expected: tuple[int, int]) -> int:
    """Open the directory above `fd`, which has to be the one the removal came down from."""
    try:
        parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
    except PermissionError:  # not root and no search right on this directory: grant it
        os.fchmod(fd, 0o700)
        parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
    found = os.fstat(parent)
    if (found.st_dev, found.st_ino) != expected:
        os.close(parent)
        raise OSError(errno.ESTALE, "a directory was moved while its files were removed")
    return parent


def remove_files(directory: Path) -> None:
    """Remove a directory of files and all it holds, however deep (`shutil.rmtree` recurses).

    Only one directory is open at a time: a tree deeper than the limit of open files (1024
    under systemd) could not be removed otherwise. The way back up goes through "..", checked
    against the directory it came from.
    A directory that is a file system of its own (`files_mount.py`) is emptied and stays.
    Errors are reported, not raised: what is left is counted again before the next run.
    """
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    except FileNotFoundError:
        return
    above: list[tuple[tuple[int, int], str]] = []  # each directory above and the name below it
    try:
        while (inner := _subdirectory(fd)) is not None or above:
            if inner is None:
                identity, name = above.pop()
                fd, below = _climb(fd, identity), fd
                os.close(below)
                os.rmdir(name, dir_fd=fd)
                continue
            here = os.fstat(fd)
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            fd, upper = os.open(inner, flags, dir_fd=fd), fd
            os.close(upper)
            above.append(((here.st_dev, here.st_ino), inner))
        if not directory.is_mount():
            directory.rmdir()
    except OSError as error:
        journal.note("plugin files", error)
    finally:
        os.close(fd)
