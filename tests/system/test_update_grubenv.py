"""grub-editenv of the sealed system (update/grubenv.py): the block GRUB and RAUC share.

GRUB writes the same block before every start (save_env) into the sectors the file has, so the
block keeps its size and place. The block before a change stays as grubenv.old for GRUB.
"""

from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import sys
from pathlib import Path
from types import ModuleType
from unittest import mock

from tests.lib.checks import CheckCase
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

UPDATE = REPO / "build/sealed/rootfs/usr/local/lib/aludra/update"


def load(name: str) -> ModuleType:
    """Load a Python file of update/ as a module of its own (`pre-install` has no ending).

    The files import each other by name, as their folder is the first of their path on the
    device: here it is put first as well.
    """
    if str(UPDATE) not in sys.path:
        sys.path.insert(0, str(UPDATE))
    path = UPDATE / (name if (UPDATE / name).is_file() else f"{name}.py")
    loader = importlib.machinery.SourceFileLoader(f"sealed_update_{name}", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


grubenv = load("grubenv")


class GrubenvCase(CheckCase):
    """A grubenv in a temporary folder, as the installer writes it."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.path = self.folder / "grubenv"
        self.path.write_bytes(grubenv.render({"ORDER": "A B", "A_OK": "1", "A_ROOTHASH": "a" * 64}))
        patches = {"LOCK": self.folder / "lock", "ESP": self.folder / "esp"}
        for name, value in patches.items():
            patch = mock.patch.object(grubenv, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def call(self, *arguments: str, path: Path | None = None) -> tuple[int, str]:
        """Run grub-editenv. Return its status and what it printed."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            status = grubenv.main([str(path or self.path), *arguments])
        return status, output.getvalue()


class BlockTest(GrubenvCase):
    """list and set as RAUC's GRUB backend calls them."""

    def test_the_block_is_what_grub_editenv_writes(self) -> None:
        block = self.path.read_bytes()
        self.check("1024 bytes", len(block) == 1024, len(block))
        self.check(
            "header, one line each, filled with #",
            block.startswith(b"# GRUB Environment Block\nORDER=A B\nA_OK=1\n")
            and block.rstrip(b"#").endswith(b"\n"),
            block[:80],
        )

    def test_list(self) -> None:
        status, printed = self.call("list")
        self.check(
            "as grub-editenv lists",
            status == 0 and printed.splitlines()[:2] == ["ORDER=A B", "A_OK=1"],
        )

    def test_set_changes_in_place_and_keeps_the_block_before(self) -> None:
        before = self.path.read_bytes()
        inode = self.path.stat().st_ino
        status, _ = self.call("set", "ORDER=B A", "B_OK=1", "B_TRY=0")
        values = grubenv.parse(self.path.read_bytes())
        self.check(
            "set", status == 0 and values["ORDER"] == "B A" and values["B_TRY"] == "0", values
        )
        self.check("the others stay", values["A_ROOTHASH"] == "a" * 64, values)
        self.check(
            "written where it was (save_env of GRUB counts on it)", self.path.stat().st_ino == inode
        )
        self.check(
            "the block before as grubenv.old", (self.folder / "grubenv.old").read_bytes() == before
        )

    def test_unset(self) -> None:
        self.call("unset", "A_OK")
        self.check("gone", "A_OK" not in grubenv.parse(self.path.read_bytes()))

    def test_nothing_changed_nothing_written(self) -> None:
        self.call("set", "A_OK=1")
        self.check(
            "no grubenv.old for a change that is none", not (self.folder / "grubenv.old").exists()
        )

    def test_too_much_for_the_block_changes_nothing(self) -> None:
        before = self.path.read_bytes()
        status, printed = self.call("set", f"B_ROOTHASH={'b' * 1000}")
        self.check("refused", status == 1 and "larger than 1024" in printed, printed)
        self.check("the block stays", self.path.read_bytes() == before)

    def test_values_that_would_break_lines_are_refused(self) -> None:
        status, _ = self.call("set", "A_OK=1\nB_OK=1")
        self.check("refused", status == 1)

    def test_a_broken_block_is_an_error(self) -> None:
        self.path.write_bytes(b"\0" * 1024)
        status, printed = self.call("list")
        self.check(
            "not read as empty", status == 1 and "not an environment block" in printed, printed
        )

    def test_usage(self) -> None:
        status, printed = self.call("create")
        self.check("unknown command", status == 2 and "Usage" in printed, printed)


class EfiPartitionTest(GrubenvCase):
    """On the device the block lies on the EFI partition, mounted only for the call."""

    def setUp(self) -> None:
        super().setUp()
        self.calls: list[list[str]] = []
        line = self.folder / "cmdline"
        line.write_text("root=/dev/mapper/root aludra.efi=PARTUUID=F07A5EA1-0001 quiet\n")
        for name, value in {
            "COMMAND_LINE": line,
            "PARTITIONS": Path("/dev/disk/by-partuuid"),
        }.items():
            patch = mock.patch.object(grubenv, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        esp = self.folder / "esp"
        (esp / "EFI/BOOT").mkdir(parents=True)
        self.inside = esp / "EFI/BOOT/grubenv"
        self.inside.write_bytes(self.path.read_bytes())

    def mounted(self, command: list[str], **_options: object) -> None:
        self.calls.append(command)

    def test_mounted_for_the_call_and_unmounted_after(self) -> None:
        with mock.patch.object(grubenv.subprocess, "run", self.mounted):
            status, _ = self.call("set", "A_TRY=1", path=self.inside)
        esp = str(self.folder / "esp")
        self.check(
            "the partition GRUB named, writable, then unmounted",
            status == 0
            and self.calls
            == [
                [
                    "mount",
                    "-t",
                    "vfat",
                    "-o",
                    "rw,noatime,flush",
                    "/dev/disk/by-partuuid/f07a5ea1-0001",
                    esp,
                ],
                ["umount", esp],
            ],
            self.calls,
        )

    def test_read_only_to_list(self) -> None:
        with mock.patch.object(grubenv.subprocess, "run", self.mounted):
            self.call("list", path=self.inside)
        self.check("ro", self.calls[0][4] == "ro", self.calls)

    def test_without_the_partition_on_the_command_line_nothing_is_mounted(self) -> None:
        (self.folder / "cmdline").write_text("root=/dev/mapper/root\n")
        with mock.patch.object(grubenv.subprocess, "run", self.mounted):
            status, printed = self.call("list", path=self.inside)
        self.check(
            "an error, no mount", status == 1 and self.calls == [] and "aludra.efi" in printed
        )
