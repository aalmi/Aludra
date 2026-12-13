"""Tests the kernel has to carry out: right here on Linux, or in the tools container.

A module with such tests loads either its kernel tests (Linux with what they need, or inside
the container) or one test that runs the whole module again in the tools container
(`display/tools/container.sh`, Debian trixie like the device), so that a run on a Mac skips
nothing but where Docker is missing.

    def load_tests(loader, tests, pattern):
        return kernel_route.suite(loader, (Plan,), Kernel, InContainer, kernel_available())
"""

from __future__ import annotations

import os
import shutil
import subprocess
import unittest
from collections.abc import Iterable

from tests.lib.paths import REPO

INSIDE = "ALUDRA_IN_TOOLS_CONTAINER"  # set when a module runs again in the container
CONTAINER = REPO / "display/tools/container.sh"
REPORT_BYTES = 4000


def inside() -> bool:
    """Tell whether this process is the run of a module inside the tools container."""
    return bool(os.environ.get(INSIDE))


def run_in_container(
    case: unittest.TestCase, module: str, names: Iterable[str], namespaces: bool = True
) -> None:
    """Run `module` as root in the tools container. Fail unless each test in `names` passed.

    `namespaces`: with the right to create namespaces and to mount (`--namespaces`).
    """
    docker = shutil.which("docker")
    asked = docker and subprocess.run([docker, "info"], capture_output=True, check=False)
    if not asked or asked.returncode:
        case.skipTest(f"Docker is not running: the kernel tests of {module} are left out")
    command = [str(CONTAINER), *(["--namespaces"] if namespaces else []), "env", f"{INSIDE}=1"]
    command += ["python3", "-B", "-m", "tests.lib.unit_job", module]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    report = done.stdout[-REPORT_BYTES:] + done.stderr[-REPORT_BYTES // 2 :]
    case.assertEqual(done.returncode, 0, report)
    for name in names:
        case.assertRegex(report, name + r"\S* \(.*\) \.\.\. ok")


def suite(
    loader: unittest.TestLoader,
    always: tuple[type[unittest.TestCase], ...],
    kernel: type[unittest.TestCase] | tuple[type[unittest.TestCase], ...],
    detour: type[unittest.TestCase],
    available: bool,
) -> unittest.TestSuite:
    """Return the tests that always run, and the kernel tests either here or by the detour."""
    kernels = kernel if isinstance(kernel, tuple) else (kernel,)
    chosen = (*always, *(kernels if available or inside() else (detour,)))
    return unittest.TestSuite(loader.loadTestsFromTestCase(case) for case in chosen)
