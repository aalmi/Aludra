"""Nothing in the data and settings of Aludra can be run as a program.

`srv-aludra.mount` and `etc-aludra.mount` mount both folders onto themselves with noexec,
nosuid and nodev. The units are read here as systemd reads them (and the image build that
switches them on runs against a stand-in container). What the kernel makes of them is tried as
root in a mount namespace of its own: a stand-in for the write-protected root with the data
folder bound onto itself, opened and closed the way the service's write window does it
(`mount -o remount,rw|ro` of the root only). Without Linux and root that part runs in the tools
container (display/tools/container.sh --namespaces), as the kernel tests of the confinement of
data parts do.
"""

from __future__ import annotations

import configparser
import os
import subprocess
import sys
import unittest
from unittest import mock

from migration.aludra_migrate import layout
from service.frame_service import paths, write_window
from tests.build.build_parts import CONFIGURATION, BuildPartCase
from tests.lib import kernel_route
from tests.lib.checks import CheckCase
from tests.lib.paths import ROOTFS
from tests.lib.temp import temp_dir
from tests.system.shell_case import ShellCase

UNITS = ROOTFS / "etc/systemd/system"
# The settings lie on the data area now. /etc/aludra stays bound for what an older version
# or the migration from before the rename leaves there until it is moved (data_area.py).
MOUNTS = {"srv-aludra.mount": paths.DATA, "etc-aludra.mount": paths.OLD_CONFIGURATION}
NO_PROGRAMS = {"noexec", "nosuid", "nodev"}

# Runs in a mount namespace of its own: $1 the folder of the stand-in root, $2 the options of
# the unit. Prints one word per step. Stops at the first step that does not go as expected.
TRIAL = r"""
set -u
base=$1
options=$2
mount -t tmpfs system "$base"
mkdir "$base/data"
cp /bin/true "$base/data/program"
mount -o remount,ro "$base"                          # the root as it boots: write-protected
mount -o "$options" "$base/data" "$base/data" || exit 1
echo bound
if ( : > "$base/data/closed" ) 2>/dev/null; then exit 1; fi
echo closed
mount -o remount,rw "$base" || exit 1                # the write window opens
: > "$base/data/written" || exit 1
echo written
if "$base/data/program" 2>/dev/null; then exit 1; fi
echo refused
mount -o remount,ro "$base" || exit 1                # ... and closes, the bind as it is
if ( : > "$base/data/again" ) 2>/dev/null; then exit 1; fi
echo closed-again
findmnt -no VFS-OPTIONS "$base/data"          # of this mount alone
"""


def unit(name: str) -> configparser.RawConfigParser:
    """Return a unit file of the project, read as systemd reads it (keys keep their case)."""
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str  # type: ignore[assignment,method-assign]  # keys keep their case
    parser.read(UNITS / name, encoding="utf-8")
    return parser


def options(name: str) -> list[str]:
    """Return the mount options of a mount unit of the project."""
    return unit(name)["Mount"]["Options"].split(",")


def kernel_available() -> bool:
    """Tell whether this process may mount (Linux, root)."""
    return sys.platform == "linux" and os.geteuid() == 0


class Units(CheckCase):
    """The two mount units, and where the image and the migration switch them on."""

    def test_both_folders_are_bound_onto_themselves_without_programs(self) -> None:
        for name, folder in MOUNTS.items():
            described = unit(name)
            mount = described["Mount"]
            self.check(f"{name}: the folder of the service", mount["Where"] == str(folder))
            self.check(f"{name}: onto itself", mount["What"] == mount["Where"])
            escaped = mount["Where"].strip("/").replace("-", "\\x2d").replace("/", "-")
            self.check(
                f"{name}: named after its place, as systemd wants", name == escaped + ".mount"
            )
            self.check(
                f"{name}: a bind, writable through the root, without programs",
                options(name) == ["bind", "rw", "nosuid", "nodev", "noexec"],
                options(name),
            )
            self.check(
                f"{name}: with the file systems",
                described["Install"]["WantedBy"] == "local-fs.target",
            )
            self.check(
                f"{name}: before the service", "aludra.service" in described["Unit"]["Before"]
            )

    def test_the_migration_switches_them_on(self) -> None:
        self.check("the migration enables both", set(MOUNTS) <= set(layout.NEW_UNITS))

    def test_the_write_window_opens_the_root_only(self) -> None:
        # The bind follows the root by itself (Kernel below). Nothing has to remount it.
        calls: list[list[str]] = []

        def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            calls.append(command)
            return subprocess.CompletedProcess(command, 0)

        with mock.patch("service.frame_service.write_window.subprocess.run", run):
            opened = write_window.WriteWindow._mount("rw")
            closed = write_window.WriteWindow._mount("ro")
        self.check(
            "remounts the root, nothing else",
            opened
            and closed
            and calls == [["mount", "-o", "remount,rw", "/"], ["mount", "-o", "remount,ro", "/"]],
            calls,
        )


class DataUnitTest(CheckCase):
    """aludra-data.service moves old settings onto the data area before anything reads them."""

    def test_unit(self) -> None:
        described = unit("aludra-data.service")
        service, order = described["Service"], described["Unit"]
        self.check(
            "runs the module of the service package once",
            service["ExecStart"] == "/usr/bin/python3 -m frame_service.data_area"
            and service["Type"] == "oneshot"
            and service["WorkingDirectory"]
            == unit("aludra.service")["Service"]["WorkingDirectory"],
            service,
        )
        readers = {"aludra.service", "aludra-display.service", "aludra-wifi.service"}
        readers.add("aludra-diagnosis.service")
        self.check(
            "before every unit that reads the settings", readers <= set(order["Before"].split())
        )
        self.check("after the mounts of both places", order["After"] == "local-fs.target")
        self.check(
            "only while something lies in the old place",
            order["ConditionDirectoryNotEmpty"] == str(paths.OLD_CONFIGURATION),
        )


class ImageUnits(BuildPartCase):
    """The image build switches both mounts on (its part runs against a stand-in container)."""

    def test_the_image_switches_them_on(self) -> None:
        (self.root / "etc/default").mkdir(parents=True)
        (self.root / "etc/aludra").mkdir()
        status = self.run_part(CONFIGURATION, PUBLIC="0")
        enabled = {w[3] for w in self.called("chroot") if w[1:3] == ["systemctl", "enable"]}
        self.check("the image enables both", status == 0 and set(MOUNTS) <= enabled, enabled)


class Card(ShellCase):
    """The photo card has no programs either, also while a script has it open for writing.

    How aludra-mount-card mounts it (ro and these options) is checked in test_photo_mount.py.
    """

    def test_the_card_has_no_programs_either(self) -> None:
        script = self.executable("open.sh", f". {self.root}/lib/common.sh\nopen_card rw\n")
        self.run_script(script)
        options = [set(line.split()[2].split(",")) for line in self.recorded()]
        self.check(
            "opened for writing: nosuid,nodev,noexec",
            len(options) == 1 and options[0] >= NO_PROGRAMS | {"rw"},
            self.recorded(),
        )


class Kernel(unittest.TestCase):
    """What the kernel makes of the options of the unit, with the write window around it."""

    def test_data_follows_the_write_window_and_runs_nothing(self) -> None:
        base = temp_dir(self)
        command = ["unshare", "--mount", "--propagation", "private", "sh", "-c", TRIAL, "trial"]
        done = subprocess.run(
            [*command, str(base), ",".join(options("srv-aludra.mount"))],
            capture_output=True,
            text=True,
            check=False,
        )
        lines = done.stdout.split()
        steps = ["bound", "closed", "written", "refused", "closed-again"]
        self.assertEqual(lines[: len(steps)], steps, done.stdout + done.stderr)
        mounted = set(lines[-1].split(","))
        self.assertLessEqual(NO_PROGRAMS | {"rw"}, mounted, lines[-1])
        self.assertEqual(done.returncode, 0, done.stderr)


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to mount."""

    def test_kernel_test_passes_in_the_container(self) -> None:
        names = ["test_data_follows_the_write_window_and_runs_nothing"]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the units, and the kernel test either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(
        loader, (Units, DataUnitTest, ImageUnits, Card), Kernel, InContainer, kernel_available()
    )
