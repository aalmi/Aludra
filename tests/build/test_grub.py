"""build/grub.sh: the start files, made with stand-ins for GRUB, and the licence of the file."""

from __future__ import annotations

from tests.build.script_case import ScriptCase, build_code
from tests.lib.paths import REPO

UUID = "f07a0a11-5c1c-4e6b-9a3d-0f0e0d0c0b0a"
# Records its call and writes, in place of the EFI program, the configuration it would carry.
MKSTANDALONE = """#!/bin/sh
echo "grub-mkstandalone $*" >> "$CALLS"
out=$4
cp "${5#boot/grub/grub.cfg=}" "$out"
"""
GRUB = REPO / "build/grub.sh"
# Split, so that reuse does not take them for the copyright and licence of this file.
IDENTIFIER = "-".join(("SPDX", "License-Identifier"))
COPYRIGHT = "-".join(("SPDX", "FileCopyrightText"))


class GrubTest(ScriptCase):
    """Four start files: two for the stick, two for the installed system."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("grub-mkstandalone", MKSTANDALONE)
        self.efi = self.work / "share/efi"

    def test_the_stick_starts_its_partition_and_the_installed_system_frintern(self) -> None:
        status = self.run_bash(GRUB, UUID, str(self.work), str(self.efi))
        self.check("grub.sh succeeds", status == 0, self.output)
        for name in ("bootia32.efi", "bootx64.efi"):
            config = (self.work / name).read_text()
            self.check(
                f"{name} looks for the partition of the stick",
                f"--fs-uuid --set=root {UUID}" in config and f"root=UUID={UUID}" in config,
                config,
            )
            self.check(f"{name}: the stick starts writable", f"{UUID} rw " in config, config)
        for name in ("bootia32-intern.efi", "bootx64-intern.efi"):
            config = (self.efi / name).read_text()
            lines = config.splitlines()
            self.check(
                f"{name} looks for the installed system by its label",
                "search --no-floppy --label FRINTERN --set=root" in lines and UUID not in config,
                config,
            )
            kernel = next(line.split() for line in lines if line.startswith("linux"))
            self.check(
                f"{name}: the kernel mounts the partition GRUB found, by its UUID, not the label "
                "again (with the stick put in it could be the other one)",
                "root=UUID=$found" in kernel
                and not any("LABEL" in word for word in kernel)
                and lines.index("probe --set=found --fs-uuid $root") - 1
                == next(i for i, line in enumerate(lines) if line.startswith("search")),
                config,
            )
            self.check(
                f"{name}: the write-protected system is mounted read-only from the start",
                "ro" in kernel and "rw" not in kernel,
                kernel,
            )
        targets = [call.split()[2] for call in self.recorded()]
        self.check("32- and 64-bit UEFI each", targets == ["i386-efi", "x86_64-efi"] * 2, targets)

    def test_without_its_three_arguments_it_stops(self) -> None:
        status = self.run_bash(GRUB, UUID, str(self.work))
        self.check("a missing argument stops it", status != 0 and "usage" in self.output)
        self.check("... before GRUB is called", self.recorded() == [])


class GrubLicenceTest(ScriptCase):
    """Only grub.sh puts GRUB together, under the licence of GRUB like the project."""

    def test_build_leaves_grub_to_its_file(self) -> None:
        code = build_code()
        self.check_text(
            "build.sh calls grub.sh",
            'bash /src/build/grub.sh "$ROOT_UUID" "$W" "$SHARED/efi"' in code,
            why="the part around it needs the kernel and start images of a real build",
        )
        others = [
            path.name
            for path in sorted((REPO / "build").glob("*.sh"))
            if path != GRUB and "grub-mkstandalone" in path.read_text(encoding="utf-8")
        ]
        self.check_text(
            "no other build script runs grub-mkstandalone",
            others == [],
            others,
            why="a program that must stand in no other build script",
        )

    def test_grub_sh_is_under_the_gpl(self) -> None:
        reuse = (REPO / "REUSE.toml").read_text(encoding="utf-8")
        entry = (
            'path = "**"\nprecedence = "aggregate"\n'
            f'{COPYRIGHT} = "2026 The Aludra authors"\n'
            f'{IDENTIFIER} = "GPL-3.0-or-later"'
        )
        self.check(
            "REUSE.toml names the GPL-3.0-or-later for it, as for every file of the project",
            entry in reuse and '"build/grub.sh"' not in reuse,
        )
        header = GRUB.read_text(encoding="utf-8").splitlines()[:3]
        self.check(
            "... and so does the file itself",
            header[2] == f"# {IDENTIFIER}: GPL-3.0-or-later",
            header,
        )
        text = (REPO / "LICENSES/GPL-3.0-or-later.txt").read_text(encoding="utf-8")
        self.check(
            "the text of the licence is there",
            text.lstrip().startswith("GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007"),
        )
