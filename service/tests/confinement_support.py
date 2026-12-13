"""The base of the kernel tests of confined data parts: a small device below a temporary folder."""

from __future__ import annotations

import contextlib
import ctypes
import os
import pwd
import signal
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.paths import SHARED_RUNTIME
from service.frame_service.plugins.executor import Executor, Job
from service.frame_service.plugins.files_mount import SOURCE
from service.tests.plugin_support import write_plugin
from tests.lib import fixtures
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

NOBODY = "nobody"
# Runs a starter of the service with another step in place of `confinement._stand_alone`, the
# step that cuts the confined process loose from its starter and hands it to the service: the
# confinement as it was before, for the counter-proof of a test.
WEAKENED = """
import os, runpy, sys
sys.path.append({parts!r})
from frame_runner import confinement
confinement._stand_alone = {stand_in}
sys.argv[0] = {starter!r}
runpy.run_path({starter!r}, run_name="__main__")
"""
# What stands in: the handle is sent, but the process stays in the session of its starter.
SAME_SESSION = "confinement._hand_over"
# Neither a session of its own nor a handle: the socket for it is only closed.
NO_HANDLE = "os.close"


def kernel_available() -> bool:
    """Tell whether this process can confine data parts itself (Linux, root)."""
    return sys.platform == "linux" and os.geteuid() == 0


def unmount_below(root: Path) -> None:
    """Unmount the file systems of plugin files a confined run mounted below `root`."""
    mounts = Path("/proc/self/mounts").read_text(encoding="utf-8").splitlines()
    places = [line.split()[1] for line in mounts if line.startswith(f"{SOURCE.decode()} ")]
    libc = ctypes.CDLL(None, use_errno=True)
    for place in places:
        if Path(place).is_relative_to(root) and libc.umount2(os.fsencode(place), 0) != 0:
            raise OSError(ctypes.get_errno(), f"umount {place}")


def processes_of(uid: int) -> list[int]:
    """Return the numbers of the processes that run under the account `uid`."""

    def owner(entry: Path) -> int | None:
        try:
            # A zombie has ended and only waits for its parent to collect it. Where nothing
            # collects (the first process of a CI container), it would stay in the list.
            fields = (entry / "stat").read_text(encoding="utf-8").rpartition(")")[2].split()
            return None if fields[0] == "Z" else entry.stat().st_uid
        except (OSError, IndexError):
            return None  # ended while the list was read

    numbered = (entry for entry in Path("/proc").iterdir() if entry.name.isdigit())
    return [int(entry.name) for entry in numbered if owner(entry) == uid]


def nothing_left_of(uid: int) -> bool:
    """Tell whether every process of the account `uid` has ended, waiting a moment for it."""
    return wait_until(lambda: not processes_of(uid), timeout=10)


def end_processes_of(uid: int) -> None:
    """Kill what a test left running under the account `uid` and wait for its end."""
    for pid in processes_of(uid):
        with contextlib.suppress(ProcessLookupError):  # ended in the meantime
            os.kill(pid, signal.SIGKILL)
    if not nothing_left_of(uid):
        raise AssertionError(f"processes of the account {uid} cannot be ended")


class ConfinedCase(unittest.TestCase):
    """Base: covered folders of a device below a temporary directory, an executor as root."""

    def setUp(self) -> None:
        """Build a small device below a temporary directory, readable for everyone."""
        self.root = temp_dir(self)
        self.root.chmod(0o755)
        # Under ./check the test directories lie in one of the runner, which only its user may
        # enter (0700). The data part runs as nobody and has to pass through it to its folder.
        shared = fixtures.temp_root()
        if shared:
            Path(shared).chmod(Path(shared).stat().st_mode | 0o011)
        self.account = pwd.getpwnam(NOBODY)
        own = tuple(self.root / name for name in ("srv", "etc", "run/frame", "tmp"))
        self.covered = (*own, *SHARED_RUNTIME)  # as on the device: /run, /var/tmp and more too
        self.files_dir = self.root / "run/frame/plugin-files/probe"
        self.addCleanup(unmount_below, self.root)  # before the directory itself is removed

    def executor(
        self, account: Any = None, time_limit_s: float = 20, slice_unit: str | None = None
    ) -> Executor:
        """Return an executor that confines data parts as `account` (default: nobody)."""
        with mock.patch.object(pwd, "getpwnam", return_value=account or self.account):
            scratch = self.root / "scratch"
            return Executor(False, scratch, time_limit_s, self.covered, slice_unit)

    def weakened(self, starter: Path, stand_in: str) -> Path:
        """Write a starter that runs `starter` with `stand_in` for `_stand_alone`. Return it."""
        path = self.root / "bin/weakened_starter.py"
        path.parent.mkdir(exist_ok=True)
        parts = str(REPO / "service/frame_service/runner")
        text = WEAKENED.format(parts=parts, stand_in=stand_in, starter=str(starter))
        path.write_text(text, encoding="utf-8")
        return path

    def job(self, name: str, source: str, request: dict[str, Any] | None = None) -> Job:
        """Write a plugin below the covered `srv` and return a fetch of it."""
        directory = write_plugin(self.root / "srv/plugins", name, source)
        return Job(directory, "fetch", request or {}, (), self.files_dir)

    def file(self, name: str) -> Path:
        """Write a secret file below the root, readable for everyone, and return its path."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("secret", encoding="utf-8")
        path.chmod(0o644)  # readable for everyone: only the confinement keeps it away
        for parent in path.relative_to(self.root).parents:
            (self.root / parent).chmod(0o755)
        return path
