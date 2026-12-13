"""A confined data part can store only in its `files_dir`, and nothing that outlives it.

Before, `/var/tmp` (on the device part of the tmpfs `/var`) was neither covered nor read-only,
anything writable the system offers (a root opened by the write window) stayed writable, and
SysV shared memory lay in the namespace of the device, where it outlives the data part and
counts against no limit of it. Linux and root, or the tools container (`kernel_route`).
"""

from __future__ import annotations

import ctypes
import os
import unittest
from pathlib import Path
from typing import Any

from service.tests.confinement_support import ConfinedCase, kernel_available
from tests.lib import kernel_route

# Every mount that may still be written, and where writing a file works.
WRITABLE = """
    import os, pathlib

    def writable_mounts():
        found = []
        for line in pathlib.Path("/proc/self/mountinfo").read_text().splitlines():
            fields = line.split()
            if "rw" in fields[5].split(","):  # the options of this mount, not of its file system
                found.append(fields[4])
        return found

    def writable_folders(tops):
        found = []
        for top in tops:
            if top.startswith(("/proc", "/sys")):
                found.append(top)  # never walked: a writable one is wrong anyway
                continue
            for folder, _inner, _files in os.walk(top):
                if os.access(folder, os.W_OK):
                    found.append(folder)
        return found

    def attempt(place):
        try:
            pathlib.Path(place, "probe-written").write_text("x")
        except OSError as error:
            return type(error).__name__
        return "written"

    def fetch(request):
        mounts = writable_mounts()
        return {"data": {
            "mounts": mounts,
            "folders": writable_folders(mounts),
            "tries": {place: attempt(place) for place in request["places"]},
            "var_tmp": sorted(os.listdir("/var/tmp")),
        }}
"""
SHARED_MEMORY = """
    import ctypes, os

    def fetch(request):
        libc = ctypes.CDLL(None, use_errno=True)
        made = libc.shmget(request["key"], 65536, 0o1000 | 0o600)  # IPC_CREAT
        return {"data": {"made": made, "namespace": os.readlink("/proc/self/ns/ipc")}}
"""
# Writable for everyone or for root on a Linux. The data part runs as neither.
SYSTEM_PLACES = ["/", "/tmp", "/var/tmp", "/dev/shm", "/dev/mqueue", "/run/lock", "/var"]  # noqa: S108
SHM_KEY = 0x46544231  # "FTB1"
IPC_RMID = 0


def remove_segment(key: int) -> None:
    """Remove a SysV shared memory segment of this namespace, should a test have left one."""
    libc = ctypes.CDLL(None, use_errno=True)
    found = libc.shmget(key, 0, 0)
    if found >= 0:
        libc.shmctl(found, IPC_RMID, None)


def segment_keys() -> set[int]:
    """Return the keys of the SysV shared memory segments of this namespace."""
    lines = Path("/proc/sysvipc/shm").read_text(encoding="ascii").splitlines()[1:]
    return {int(line.split()[0]) for line in lines}


class Kernel(ConfinedCase):
    """Where a confined data part can put something."""

    def run_probe(self, source: str, request: dict[str, Any]) -> dict[str, Any]:
        outcome = self.executor().run(self.job("probe", source, request))
        self.assertIsNotNone(outcome.result, outcome.error)
        return dict((outcome.result or {})["data"])

    def test_only_its_files_dir_can_be_written(self) -> None:
        own = str(self.files_dir)
        places = [*SYSTEM_PLACES, str(self.root), str(self.root / "srv/plugins/probe"), own]
        seen = self.run_probe(WRITABLE, {"places": places})
        self.assertEqual(seen["mounts"], [own], "every other mount is read-only")
        self.assertEqual(seen["folders"], [own])
        tries = seen["tries"]
        self.assertEqual(tries.pop(own), "written")
        self.assertEqual([place for place, result in tries.items() if result == "written"], [])

    def test_temporary_files_of_the_system_are_hidden(self) -> None:
        mark = Path("/var/tmp", f"aludra-probe-{os.getpid()}")  # noqa: S108 - the place tested
        mark.write_text("secret", encoding="utf-8")
        mark.chmod(0o644)
        self.addCleanup(mark.unlink)
        seen = self.run_probe(WRITABLE, {"places": []})
        self.assertEqual(seen["var_tmp"], [])

    def test_shared_memory_is_its_own_and_gone_with_it(self) -> None:
        self.addCleanup(remove_segment, SHM_KEY)
        seen = self.run_probe(SHARED_MEMORY, {"key": SHM_KEY})
        self.assertGreaterEqual(seen["made"], 0, "the data part could make a segment")
        self.assertNotEqual(seen["namespace"], str(Path("/proc/self/ns/ipc").readlink()))
        self.assertNotIn(SHM_KEY, segment_keys(), "the segment outlived the data part")


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to make namespaces."""

    def test_kernel_tests_pass_in_the_container(self) -> None:
        names = [name for name in dir(Kernel) if name.startswith("test_")]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the kernel tests either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(loader, (), Kernel, InContainer, kernel_available())
