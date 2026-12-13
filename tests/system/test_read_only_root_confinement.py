"""The service works on a read-only system as long as its data area and /run are writable.

What the sealed system image needs (docs/updates.md): everything the service writes
lies on the data area or in memory. As root in a mount namespace of its own, `read_only_trial`
makes a device whose file system is read-only, with `data/` and `run/` as file systems of their
own, and uses the service there (settings, a paired phone, an upload, the first photo shown).
Without Linux and root it runs in the tools container (display/tools/container.sh --namespaces).
The service runs in test mode: what it writes on the device beside its paths (the time zone, the
hardware clock) is not covered here.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

from tests.lib import kernel_route
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

# What the service leaves on the data area after this use. The duration of the start is kept
# only within two minutes of the start of the kernel, which a test cannot count on.
EXPECTED = {"configuration", "end.json", "paired-devices.json", "photos", "starts.jsonl", "thumbs"}


def kernel_available() -> bool:
    """Tell whether this process may mount (Linux, root)."""
    return sys.platform == "linux" and os.geteuid() == 0


class Kernel(unittest.TestCase):
    """The trial in a mount namespace of its own."""

    def test_the_service_writes_only_its_data_area_and_run(self) -> None:
        device, logs = temp_dir(self), temp_dir(self)
        command = ["unshare", "--mount", "--propagation", "private", sys.executable, "-B"]
        command += ["-m", "tests.system.read_only_trial", str(device), str(logs)]
        done = subprocess.run(
            command, cwd=REPO, capture_output=True, text=True, timeout=300, check=False
        )
        self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-3000:])
        found = json.loads(done.stdout.splitlines()[-1])
        self.assertEqual(found["system"], "Read-only file system", "the trial is real")
        answers = (found["settings"], found["upload"], found["shown"])
        self.assertEqual(answers, (200, 200, 200), found)
        self.assertEqual(found["interval_s"], 17, "the setting is kept")
        self.assertEqual(found["photos"], 1, "the upload is kept")
        self.assertLessEqual(EXPECTED, set(found["files"]), found["files"])
        self.assertEqual(found["old place"], [])
        self.assertEqual(found["refused"], [], "no write was refused")


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to mount."""

    def test_kernel_test_passes_in_the_container(self) -> None:
        names = ["test_the_service_writes_only_its_data_area_and_run"]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the kernel test either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(loader, (), Kernel, InContainer, kernel_available())
