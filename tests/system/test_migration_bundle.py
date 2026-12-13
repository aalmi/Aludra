"""The bundle for existing devices, the names of the migration beside the rest of the project."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tarfile

from build import migration_bundle
from migration.aludra_migrate import layout
from service.frame_service import paths
from tests.build.script_case import build_code
from tests.lib.checks import CheckCase
from tests.lib.paths import ROOTFS
from tests.lib.temp import temp_dir
from tests.system import migration_device
from tests.system.migration_case import EPOCH, MigrationCase, bundle_folder, stand_in_project

UNITS = ROOTFS / "etc/systemd/system"


class BundleTest(CheckCase):
    """build/migration_bundle.py: what it packs, and that the same input gives the same bytes."""

    def test_the_bundle_holds_the_files_of_an_image(self) -> None:
        folder = bundle_folder()
        manifest = json.loads((folder / migration_bundle.MANIFEST).read_text())
        files = folder / migration_bundle.FILES
        present = sorted(str(p.relative_to(files)) for p in files.rglob("*") if p.is_file())
        self.check("the manifest names every file", sorted(manifest["files"]) == present)
        # Finder's .DS_Store is no part of rootfs/: the build leaves it out as well.
        found = (p for p in ROOTFS.rglob("*") if p.is_file() and p.name != ".DS_Store")
        rootfs = sorted(str(p.relative_to(ROOTFS)) for p in found)
        self.check("every file of rootfs/", set(rootfs) <= set(present), set(rootfs) - set(present))
        wanted = (
            "usr/local/lib/aludra/service/frame_service/legacy_import/__main__.py",
            "usr/local/lib/aludra/plugins/clock/plugin.json",
            "usr/local/lib/aludra/remote/page/index.html",
            "usr/local/lib/aludra/display/aludra-display",
            "usr/local/share/aludra/version",
            "usr/local/share/aludra/rootfs-files",
            "usr/local/share/doc/aludra/LICENSE",
            "usr/local/share/doc/aludra/NOTICE",
            "usr/local/share/doc/aludra/Unicode-3.0.txt",
            "usr/local/share/doc/aludra/BSD-2-Clause.txt",
        )
        self.check(
            "service, plugins, page, display, version, licence and notice",
            set(wanted) <= set(present),
            set(wanted) - set(present),
        )
        unwanted = [p for p in present if "/tests/" in p or "__pycache__" in p or "/example/" in p]
        self.check("no tests, no compiled files, no template plugin", unwanted == [], unwanted)
        modes = manifest["files"]
        self.check(
            "scripts and the display are executable",
            modes["usr/local/bin/aludra-install"]["mode"] == 0o755
            and modes["usr/local/lib/aludra/display/aludra-display"]["mode"] == 0o755,
        )
        self.check(
            "the version is the date of the commit",
            manifest["version"] == "2025-11-24",
            manifest["version"],
        )

    def test_the_archive_is_reproducible_and_has_its_checksum(self) -> None:
        work = temp_dir(self)
        stand_in_project(work / "project")
        first = migration_bundle.build(work / "project", work / "one", EPOCH)
        second = migration_bundle.build(work / "project", work / "two", EPOCH)
        self.check("the same input gives the same bytes", first.read_bytes() == second.read_bytes())
        line = (work / "one" / f"{first.name}.sha256").read_text()
        digest = hashlib.sha256(first.read_bytes()).hexdigest()
        self.check(
            "the checksum file is in the form of sha256sum",
            line == f"{digest}  {first.name}\n",
            line,
        )
        with tarfile.open(first) as packed:
            members = packed.getmembers()
        self.check("one folder", {m.name.split("/")[0] for m in members} == {migration_bundle.NAME})
        self.check(
            "everything belongs to root",
            {(m.uid, m.gid, m.uname) for m in members} == {(0, 0, "root")},
        )

    def test_without_a_built_display_there_is_no_bundle(self) -> None:
        work = temp_dir(self)
        stand_in_project(work / "project")
        (work / "project" / migration_bundle.DISPLAY).unlink()
        with self.assertRaises(migration_bundle.BundleError):
            migration_bundle.build(work / "project", work / "out", EPOCH)
        self.check("nothing written", not (work / "out").exists())


class ToolTest(MigrationCase):
    """The packed tool runs with nothing but Python."""

    def test_the_packed_tool_runs(self) -> None:
        self.old_device("A")
        tool = bundle_folder() / migration_bundle.TOOL
        done = subprocess.run(
            [sys.executable, "-I", str(tool), "check", "--root", str(self.root)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.check(
            "check from the zip",
            done.returncode == 0 and "prepare would" in done.stdout,
            done.stdout + done.stderr,
        )
        self.check(
            "it found its bundle beside itself", "checksums match" in done.stdout, done.stdout
        )


class NamesTest(CheckCase):
    """The units the migration enables are those an image of today enables."""

    def test_new_units_are_those_of_the_image(self) -> None:
        loop = next(line for line in build_code() if line.startswith("for u in "))
        image = {
            name
            for name in loop[len("for u in ") :].split(";")[0].split()
            if name.startswith("aludra") or name.endswith(".mount")
        }
        image.add("aludra-ssh-host-keys.service")  # access.sh enables it with the SSH server
        self.check("the same units", set(layout.NEW_UNITS) == image, set(layout.NEW_UNITS) ^ image)
        shipped = {path.name for path in (*UNITS.glob("*.service"), *UNITS.glob("*.mount"))}
        self.check(
            "each has its file in rootfs/",
            set(layout.NEW_UNITS) == shipped,
            set(layout.NEW_UNITS) ^ shipped,
        )

    def test_every_old_unit_has_a_successor(self) -> None:
        for kind in ("A", "V1"):
            old = set(migration_device.old_units(kind))
            self.check(
                f"{kind}: all old units are known",
                old == set(layout.UNIT_SUCCESSORS),
                old ^ set(layout.UNIT_SUCCESSORS),
            )

    def test_the_resume_unit_belongs_to_the_migration_alone(self) -> None:
        self.check("not part of an image", not (UNITS / layout.RESUME_UNIT).exists())
        text = layout.RESUME_UNIT_TEXT
        self.check(
            "starts the installed tool",
            f"ExecStart=/usr/bin/python3 -B {layout.INSTALLED_TOOL} resume" in text,
        )
        self.check("only with an intent", f"ConditionPathExists={layout.INTENT}" in text)
        limit = [line for line in text.splitlines() if line.startswith("TimeoutStartSec=")]
        self.check(
            "it has a time limit, far above the seconds a switch takes",
            limit == [f"TimeoutStartSec={layout.RESUME_TIMEOUT_S}"]
            and 120 <= layout.RESUME_TIMEOUT_S <= 600,
            limit,
        )
        self.check(
            "before every unit of either state",
            "DefaultDependencies=no" in text and "Before=sysinit.target" in text,
        )
        self.check(
            "enabled for that target",
            f"WantedBy={layout.RESUME_WANTED_BY}" in text
            and layout.RESUME_WANTED_BY == "sysinit.target",
        )

    def test_the_paths_are_those_of_the_service(self) -> None:
        self.check(
            "data",
            str(paths.DATA) == layout.NEW_DATA
            # The migration fills the old place of the settings, the new state moves them on.
            and str(paths.OLD_CONFIGURATION) == layout.NEW_CONFIGURATION,
        )
        self.check("card", str(paths.CARD) == layout.NEW_CARD)
