"""The start of the sealed system: GRUB (build/grub.sh --sealed) and the files only it carries.

The whole image (build/sealed.sh, dm-verity, dracut) needs the build container. build/vm-check.sh
starts it in a VM. Here GRUB is a stand-in that writes the configuration it would carry, and the
units of build/sealed/rootfs are read.
"""

from __future__ import annotations

import re

from tests.build.script_case import ScriptCase
from tests.build.test_grub import GRUB, MKSTANDALONE
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO

OFFSET = "3221225472"
SEALED = REPO / "build/sealed"
SYSTEM_UNITS = SEALED / "rootfs/etc/systemd/system"


class SealedGrubTest(ScriptCase):
    """GRUB finds the system on its own drive by partition number, the system brings the rest."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("grub-mkstandalone", MKSTANDALONE)
        self.efi, self.boot = self.work / "efi", self.work / "boot"

    def make(self, **variables: str) -> tuple[list[str], str]:
        status = self.run_bash(GRUB, "--sealed", str(self.efi), str(self.boot), OFFSET, **variables)
        self.check("grub.sh succeeds", status == 0, self.output)
        embedded = (self.efi / "bootia32.efi").read_text().splitlines()
        return embedded, (self.boot / "grub/aludra.cfg").read_text()

    def test_grub_looks_on_the_drive_it_was_started_from(self) -> None:
        embedded, _ = self.make()
        self.check(
            "from fw_path, the place GRUB was loaded from",
            "regexp --set=1:disk '^\\(([^,)]+)' \"$fw_path\"" in embedded,
            embedded,
        )
        stripped = {line.strip() for line in embedded}
        self.check(
            "partitions by number: efi 1, system-a 2, system-b 3, data 4",
            {
                "set env=($disk,gpt1)/EFI/BOOT/grubenv",
                "set root=($disk,gpt2)",
                "set root=($disk,gpt3)",
                "probe --set=data --part-uuid ($disk,gpt4)",
            }
            <= stripped,
            embedded,
        )
        self.check(
            "never by a name (stick and tablet carry the same)",
            not any("--label" in line or "search" in line for line in embedded),
            embedded,
        )
        self.check(
            "the configuration of the system in the same context (configfile hides the variables)",
            "source /boot/grub/aludra.cfg" in embedded
            and not any("configfile" in line for line in embedded),
        )
        self.check("no shell of GRUB when nothing starts", embedded[-1] == "reboot", embedded[-3:])
        programs = sorted(path.name for path in self.efi.iterdir())
        self.check(
            "one program for 32- and one for 64-bit UEFI, nothing else",
            programs == ["bootia32.efi", "bootx64.efi"],
            programs,
        )

    def test_grub_reads_and_writes_only_its_names(self) -> None:
        embedded, _ = self.make()
        stripped = {line.strip() for line in embedded}
        names = "ORDER A_OK A_TRY A_PROVEN B_OK B_TRY B_PROVEN A_ROOTHASH B_ROOTHASH ALUDRA_STICK"
        self.check(
            "only the names it needs from grubenv, and only the tries back",
            f"load_env --file $env {names}" in stripped
            and [line for line in stripped if line.startswith("save_env")]
            == ["save_env --file $env A_TRY B_TRY"],
            embedded,
        )

    def test_the_kernel_checks_the_system_with_dm_verity(self) -> None:
        _, slot = self.make()
        kernel = next(
            line.split() for line in slot.splitlines() if line.strip().startswith("linux")
        )
        wanted = {
            "root=/dev/mapper/root",
            "ro",
            "roothash=$roothash",
            "systemd.verity_root_data=PARTUUID=$slot",
            "systemd.verity_root_hash=PARTUUID=$slot",
            f"systemd.verity_root_options=hash-offset={OFFSET},restart-on-corruption",
            "aludra.data=PARTUUID=$data",
            # for RAUC (update/prepare, /etc/rauc/system.conf): the running slot and the partitions
            "rauc.slot=$chosen",
            "aludra.efi=PARTUUID=$efi",
            "aludra.slot-a=PARTUUID=$slot_a",
            "aludra.slot-b=PARTUUID=$slot_b",
        }
        self.check(
            "verity from the root hash of grubenv, hash tree behind the data",
            wanted <= set(kernel),
            kernel,
        )
        self.check(
            "no shell in the start image, a failure restarts",
            {"rd.shell=0", "rd.emergency=reboot", "panic=10"} <= set(kernel),
            kernel,
        )
        self.check("no fsck of the read-only root", "fsck.mode=skip" in kernel, kernel)
        self.check(
            "nothing starts without root hash, slot and data area",
            slot.splitlines()[0] == 'if [ -n "$roothash" -a -n "$slot" -a -n "$data" ]; then',
            slot,
        )
        self.check(
            "the stick says it is one",
            'if [ "$ALUDRA_STICK" = 1 ]; then set medium=aludra.stick' in slot,
            slot,
        )

    def test_kernel_extra_is_for_a_test_image(self) -> None:
        _, plain = self.make()
        _, extra = self.make(KERNEL_EXTRA="console=ttyS0,115200")
        self.check("without it nothing more", "console=" not in plain, plain)
        self.check(
            "with it at the end of the line",
            re.search(r"console=ttyS0,115200\n", extra) is not None,
            extra,
        )

    def test_without_its_arguments_it_stops(self) -> None:
        status = self.run_bash(GRUB, "--sealed", str(self.efi), str(self.boot))
        self.check("a missing argument stops it", status != 0 and "usage" in self.output)
        self.check("... before GRUB is called", self.recorded() == [])


def entries(path: str, section: str, key: str) -> list[str]:
    """Return every value of a key in a section of a unit or drop-in of build/sealed/rootfs."""
    current, found = "", []
    for line in (SYSTEM_UNITS / path).read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            current = line.strip("[]")
        elif current == section and line.startswith(f"{key}="):
            found.append(line.split("=", 1)[1])
    return found


class SealedUnitsTest(CheckCase):
    """No shell, and the installer only on the stick."""

    def test_an_emergency_restarts(self) -> None:
        for name in ("emergency", "rescue"):
            starts = entries(f"{name}.service.d/aludra.conf", "Service", "ExecStart")
            self.check(
                f"{name}: the shell is replaced by a restart",
                starts == ["", "/usr/bin/systemctl --force reboot"],
                starts,
            )

    def test_the_installer_runs_only_on_the_stick(self) -> None:
        unit = "aludra-install.service.d/sealed.conf"
        self.check(
            "only with aludra.stick",
            entries(unit, "Unit", "ConditionKernelCommandLine") == ["aludra.stick"],
        )
        self.check(
            "and today's trigger only",
            entries(unit, "Unit", "ConditionPathExists") == ["", "/media/card/aludra-install.txt"],
        )

    def test_the_display_gives_way_only_where_the_installer_runs(self) -> None:
        unit = "aludra-display.service.d/sealed.conf"
        self.check(
            "the conditions of the unit go", entries(unit, "Unit", "ConditionPathExists")[0] == ""
        )
        self.check(
            "it runs where it is no stick or where there is no trigger",
            entries(unit, "Unit", "ConditionKernelCommandLine") == ["|!aludra.stick"]
            and entries(unit, "Unit", "ConditionPathExists")[1:]
            == ["|!/media/card/aludra-install.txt"],
        )


class SealedLayoutTextTest(CheckCase):
    """What build/sealed.sh does to the system that only the build container can run."""

    def test_nothing_waits_to_write_into_the_sealed_system(self) -> None:
        code = (REPO / "build/sealed.sh").read_text(encoding="utf-8")
        self.check_text(
            "console-setup keeps its cache in /etc and fails there: masked",
            'chroot "$S" systemctl mask console-setup.service' in code,
            why="the overlay and chroot need the build container",
        )
        self.check_text(
            "the bind mount of the data area goes: the start image mounts the partition",
            'chroot "$S" systemctl disable srv-aludra.mount' in code,
            why="the overlay and chroot need the build container",
        )
