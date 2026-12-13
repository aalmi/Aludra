"""Who keeps the root file system from going back to read-only.

Linux refuses `mount -o remount,ro /` while a process holds a file of it open for writing, or
holds a file that was removed meanwhile (a deleted file lives on until it is closed, and a program
or library replaced under a running process is one). The migration itself holds neither: its
lock lies in /run, the bundle in /tmp, every file it writes is closed after its fsync, and the
tool is read from its zip file only while modules are imported. When the remount fails, the
processes found here are named, so that the owner sees which one to restart.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

ACCESS_MODE, READ_ONLY = 0o3, 0o0
DELETED = " (deleted)"
SHOWN = 5
MAPS_FIELDS = 6  # address, rights, offset, device, inode, path


def _writing(fdinfo: Path) -> bool:
    for line in fdinfo.read_text(encoding="ascii").splitlines():
        if line.startswith("flags:"):
            return int(line.split()[1], 8) & ACCESS_MODE != READ_ONLY
    return False


def _open_files(process: Path, device: int) -> list[str]:
    found = []
    for descriptor in (process / "fd").iterdir():
        try:
            status = descriptor.stat()
            target = str(descriptor.readlink())
            if status.st_dev != device or not stat.S_ISREG(status.st_mode):
                continue
            if target.endswith(DELETED):
                found.append(f"{target[: -len(DELETED)]} (removed, still open)")
            elif _writing(process / "fdinfo" / descriptor.name):
                found.append(f"{target} (open for writing)")
        except OSError:  # closed meanwhile
            continue
    return found


def _mapped_deleted(process: Path, device: int) -> list[str]:
    wanted = f"{os.major(device):02x}:{os.minor(device):02x}"
    found = set()
    for line in (process / "maps").read_text(encoding="utf-8", errors="replace").splitlines():
        fields = line.split(maxsplit=MAPS_FIELDS - 1)
        if len(fields) == MAPS_FIELDS and fields[3] == wanted and fields[5].endswith(DELETED):
            found.add(f"{fields[5][: -len(DELETED)]} (removed, still in use)")
    return sorted(found)


def holders(device: int, proc: Path = Path("/proc")) -> list[str]:
    """Return the processes that keep the file system `device` writable, one line each."""
    lines = []
    for process in sorted(proc.iterdir(), key=lambda path: path.name):
        if not process.name.isdigit():
            continue
        try:
            name = (process / "comm").read_text(encoding="utf-8").strip()
            files = _open_files(process, device) + _mapped_deleted(process, device)
        except OSError:  # ended meanwhile, or not ours to look at
            continue
        lines += [f"{name} ({process.name}): {file}" for file in files]
    return lines


def explain(device: int, proc: Path = Path("/proc")) -> str:
    """Return a note why the root stays writable, naming what keeps it so where it can."""
    found = holders(device, proc) if proc.is_dir() else []
    note = "note: the system stays writable until the next restart"
    if not found:
        return note + " (mount found it busy, but no process holding a file was seen)"
    shown = found[:SHOWN] + ([f"... and {len(found) - SHOWN} more"] if len(found) > SHOWN else [])
    return note + ". It is held by:\n  " + "\n  ".join(shown)
