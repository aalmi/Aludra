"""Locks the process of a data part in, with what the Linux kernel offers and nothing else.

The starter begins as root on the device and calls `enter` before it loads the plugin:

1. new network namespace: no network device but a loopback that is down, so the process
   reaches nothing by itself. Its connections come from the broker of the service (`guard`).
2. new mount namespace: an empty, read-only file system lies over each of the `hide`
   directories (photos, settings, the card, the files of the other plugins, `/tmp`,
   `/var/tmp`, and `/run`, `/dev/shm` and `/dev/mqueue` with the sockets and queues of the
   system), with only the `keep` directories inside them bound back (the plugin's own folder
   and its `files_dir`). What lies outside stays visible.
   Then every mount of the namespace is made read-only (`mount_setattr(2)`, recursively from
   `/`), except the `write` directories (the `files_dir`): whatever the system offers to
   write to (`/var/tmp`, a root opened by the write window), a data part can store only there.
   The namespace has its own SysV IPC as well: shared memory it makes is gone with it and is
   never counted against anything of the device.
3. the unprivileged account of data parts, without supplementary groups, and
   `no_new_privs`, so no set-user-id program can give the rights back.
4. new process namespace: the starter forks, and the data part runs as process 1 of a
   namespace of its own while the starter waits for it. When that process ends, the kernel
   ends every process in the namespace, also one that left the process group with a session
   of its own. Before anything foreign is loaded, that first process takes a session of its
   own and sends a pidfd of itself to the service (`_stand_alone`): the starter runs under
   the same account, and no signal of the data part may reach it. At the end of every run
   the service kills the first process through that pidfd, whatever became of the starter,
   then the group of the starter.

No new dependency: `unshare(2)`, `mount(2)`, `mount_setattr(2)` (Linux 5.12) and `prctl(2)`
through `ctypes`. It is not a
container: `/proc` and the read-only system stay visible, and data parts running at the
same moment share one account (docs/architecture.md). They cannot signal each
other, since each knows only the process numbers of its own namespace.
"""

from __future__ import annotations

import _socket  # `socket` itself costs 5 ms to import (see below), this one nothing
import ctypes
import os
import struct
import sys

# Neither `pathlib` nor `typing`: the starter of the image converter loads this module for
# every picture, and the two cost more to import than the rest of the start together (measured
# in the tools container: 10 of 25 ms).
TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any

CLONE_NEWNS = 0x00020000
CLONE_NEWNET = 0x40000000
CLONE_NEWPID = 0x20000000
CLONE_NEWIPC = 0x08000000
SIGNAL_EXIT_BASE = 128  # the exit status a shell gives a process ended by a signal
MS_RDONLY, MS_NOSUID, MS_NODEV, MS_NOEXEC = 1, 2, 4, 8
MS_REMOUNT, MS_BIND, MS_REC, MS_PRIVATE = 32, 4096, 16384, 1 << 18
PR_SET_NO_NEW_PRIVS = 38
O_PATH = getattr(os, "O_PATH", 0o10000000)  # the value of Linux, other systems never get here
EMPTY_FLAGS = MS_NOSUID | MS_NODEV | MS_NOEXEC
# Holds only the mount points of the kept directories.
EMPTY_FILE_SYSTEM = (b"tmpfs", b"size=64k,mode=0755")
NO_FILE_SYSTEM = (None, None)
# mount_setattr(2): the same number on every architecture (added after the tables were unified).
MOUNT_SETATTR = 442
AT_FDCWD, AT_RECURSIVE = -100, 0x8000
MOUNT_ATTR_RDONLY, MOUNT_ATTR_NOSUID, MOUNT_ATTR_NODEV, MOUNT_ATTR_NOEXEC = 1, 2, 4, 8
WRITABLE_ATTR = MOUNT_ATTR_NOSUID | MOUNT_ATTR_NODEV | MOUNT_ATTR_NOEXEC


class _MountAttr(ctypes.Structure):
    _fields_ = (
        ("attr_set", ctypes.c_uint64),
        ("attr_clr", ctypes.c_uint64),
        ("propagation", ctypes.c_uint64),
        ("userns_fd", ctypes.c_uint64),
    )


class ConfinementError(Exception):
    """The kernel refused a step. The plugin must not run then."""


def plan(hide: list[str], keep: list[str]) -> list[tuple[str, list[str]]]:
    """Return the directories to cover, each with the kept directories to bind back into it.

    A directory inside another one to cover is covered with it. A directory that is kept
    itself or lies inside a kept one is not covered (keeping wins). A kept directory inside
    another kept one needs no binding of its own.
    """
    kept = sorted({_clean(path) for path in keep})  # a directory before what lies in it
    kept = [path for path in kept if not any(_inside(path, outer) for outer in kept)]
    tops: list[str] = []
    for path in sorted({_clean(path) for path in hide}):
        if any(_inside(path, top) for top in tops):
            continue
        if any(path == one or _inside(path, one) for one in kept):
            continue
        tops.append(path)
    return [(top, [path for path in kept if _inside(path, top)]) for top in tops]


def enter(
    hide: list[str], keep: list[str], write: list[str], account: tuple[int, int], handle: int
) -> None:
    """Confine this process for good (root only). Raise ConfinementError if a step fails.

    `account` is the user and group the data part runs as. `handle` is an open Unix socket of
    the service: the first process of the new namespace sends a pidfd of itself through it
    and closes it.
    """
    libc = ctypes.CDLL(None, use_errno=True)
    _check(libc.unshare(CLONE_NEWNS | CLONE_NEWNET | CLONE_NEWPID | CLONE_NEWIPC), "unshare")
    _run_as_first_process(libc, account, handle)
    working_directory = os.getcwd()  # noqa: PTH109 - no pathlib here (see the imports)
    _mount(libc, None, "/", MS_REC | MS_PRIVATE)
    _cover(libc, hide, keep)
    _read_only_but(libc, write)
    os.chdir(working_directory)  # now the bound directory, not the one beneath the cover
    _drop_rights(libc, *account)


def _cover(libc: Any, hide: list[str], keep: list[str]) -> None:
    """Lay an empty read-only file system over each hidden directory, the kept ones bound back."""
    for top, inner in plan([path for path in hide if os.path.isdir(path)], keep):  # noqa: PTH112
        # Opened in the new namespace: only a mount of the own namespace can be bound.
        held = {path: os.open(path, O_PATH | os.O_DIRECTORY) for path in inner}
        try:
            _mount(libc, b"none", top, EMPTY_FLAGS, EMPTY_FILE_SYSTEM)
            for path, fd in held.items():
                os.makedirs(path, exist_ok=True)  # noqa: PTH103
                _mount(libc, f"/proc/self/fd/{fd}", path, MS_BIND | MS_REC)
            _mount(libc, None, top, MS_REMOUNT | MS_RDONLY | EMPTY_FLAGS)
        finally:
            for fd in held.values():
                os.close(fd)


def _read_only_but(libc: Any, write: list[str]) -> None:
    """Make every mount read-only, except the `write` directories (without programs there)."""
    for path in write:
        _mount(libc, path, path, MS_BIND)  # a mount of its own, whatever it lay on
    _set_attributes(libc, "/", AT_RECURSIVE, MOUNT_ATTR_RDONLY, 0)
    for path in write:
        _set_attributes(libc, path, 0, WRITABLE_ATTR, MOUNT_ATTR_RDONLY)


def _set_attributes(libc: Any, path: str, flags: int, wanted: int, cleared: int) -> None:
    """Call mount_setattr(2) on the mount at `path`."""
    attributes = _MountAttr(wanted, cleared, 0, 0)
    status = libc.syscall(
        MOUNT_SETATTR,
        AT_FDCWD,
        path.encode(),
        ctypes.c_uint(flags),
        ctypes.byref(attributes),
        ctypes.c_size_t(ctypes.sizeof(attributes)),
    )
    _check(status, f"mount_setattr {path}")


def _drop_rights(libc: Any, uid: int, gid: int) -> None:
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    _check(libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0), "prctl")


def _stand_alone(handle: int) -> None:
    """Cut the first process of the namespace loose from the starter. Hand it to the service.

    A session of its own: the starter runs under the same account, and a signal to the group
    (`kill(0, ...)`) would end the starter while this process, the first of its namespace,
    ignores it and runs on with nobody waiting for it. The numbers of the starter mean
    nothing in here, so from now on nothing in the namespace can name it.
    """
    os.setsid()
    _hand_over(handle)


def _hand_over(handle: int) -> None:
    """Send a pidfd of this process to the service through the socket `handle`. Close that.

    With it the service ends the namespace at the end of every run, whatever became of the
    starter. The socket is closed before anything foreign runs, so only this one message
    ever travels through it.
    """
    channel = _socket.socket(fileno=handle)
    try:
        # Linux only, like all of this. Looked up so that the checks pass on macOS as well.
        open_handle = getattr(os, "pidfd_open", None)
        if open_handle is None:
            raise ConfinementError("this system has no pidfd")
        own = open_handle(os.getpid())
        rights = (_socket.SOL_SOCKET, _socket.SCM_RIGHTS, struct.pack("i", own))
        channel.sendmsg([b"\0"], [rights])
        os.close(own)
    finally:
        channel.close()


def _run_as_first_process(libc: Any, account: tuple[int, int], handle: int) -> None:
    """Fork into the new process namespace. Only the child returns, the starter waits.

    Forked while still root: the limit of processes holds for the account of data parts,
    which other data parts may be using at the moment. The starter gives up its rights at
    once, ends with the status of the child and writes nothing: the answer of the data part
    comes from the child, which inherited every open file.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    child = os.fork()
    if child == 0:
        _stand_alone(handle)
        return
    try:
        _drop_rights(libc, *account)
    finally:
        _, status = os.waitpid(child, 0)
        code = os.waitstatus_to_exitcode(status)
        os._exit(code if code >= 0 else SIGNAL_EXIT_BASE - code)


def _clean(path: str) -> str:
    return os.path.normpath(path)


def _inside(path: str, directory: str) -> bool:
    return path != directory and path.startswith(directory.rstrip("/") + "/")


def _encoded(value: str | bytes | None) -> bytes | None:
    return value.encode() if isinstance(value, str) else value


def _mount(
    libc: Any,
    source: str | bytes | None,
    target: str,
    flags: int,
    file_system: tuple[bytes | None, bytes | None] = NO_FILE_SYSTEM,
) -> None:
    """Call mount(2). `file_system` is its type and its options."""
    kind, options = file_system
    status = libc.mount(_encoded(source), target.encode(), kind, ctypes.c_ulong(flags), options)
    _check(status, f"mount {target}")


def _check(status: int, step: str) -> None:
    if status != 0:
        number = ctypes.get_errno()
        raise ConfinementError(f"{step}: {os.strerror(number)}")
