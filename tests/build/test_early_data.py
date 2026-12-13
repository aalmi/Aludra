"""aludra-early-data, in the start image of the sealed system: data area and machine ID.

The script runs against a temporary directory: the kernel command line, the device of the data
area and /run are files there, e2fsck and mount are stand-ins that note their call.
"""

from __future__ import annotations

from tests.build.script_case import ScriptCase
from tests.lib.paths import REPO

SCRIPT = REPO / "build/sealed/dracut/90aludra/aludra-early-data"
DATA = "F07A5EA1-0004-4000-8000-000000000004"
COMMAND_LINE = f"BOOT_IMAGE=/boot/vmlinuz root=/dev/mapper/root aludra.data=PARTUUID={DATA} quiet\n"
KEPT = "0123456789abcdef0123456789abcdef"
# e2fsck answers with the status of the variable CHECKED. mount notes its call and nothing else.
E2FSCK = '#!/bin/sh\necho "e2fsck $*" >> "$CALLS"\nexit "${CHECKED:-0}"\n'
MOUNT = '#!/bin/sh\necho "mount $*" >> "$CALLS"\n'


class EarlyDataTest(ScriptCase):
    """Mounted when it is sound, a machine ID kept there, the start never stopped."""

    def setUp(self) -> None:
        super().setUp()
        self.root = self.work / "root"
        self.data = self.root / "sysroot/srv/aludra"
        self.data.mkdir(parents=True)
        (self.root / "run").mkdir()
        (self.root / "proc/sys/kernel/random").mkdir(parents=True)
        (self.root / "proc/sys/kernel/random/uuid").write_text(
            "4c1e5ad0-77a3-4b5e-9d4e-0f1e2d3c4b5a\n"
        )
        (self.root / "proc/cmdline").write_text(COMMAND_LINE)
        (self.root / "dev/disk/by-partuuid").mkdir(parents=True)
        (self.root / f"dev/disk/by-partuuid/{DATA.lower()}").write_text("")
        self.stand_in("e2fsck", E2FSCK)
        self.stand_in("mount", MOUNT)
        text = SCRIPT.read_text(encoding="utf-8")
        for fixed in ("/proc/", "/dev/disk/", "/run/"):
            text = text.replace(fixed, f"{self.root}{fixed}")
        # The device of the data area is a file here, not a block device.
        self.script = self.work / "early-data"
        self.script.write_text(text.replace('[ ! -b "$device" ]', '[ ! -e "$device" ]'))

    def start(self, **variables: str) -> int:
        return self.run_bash(self.script, NEW_ROOT=str(self.root / "sysroot"), **variables)

    def machine_id(self) -> str:
        return (self.root / "run/machine-id").read_text().strip()

    def test_a_new_data_area_gets_a_machine_id(self) -> None:
        self.check("the start goes on", self.start() == 0, self.output)
        device = f"{self.root}/dev/disk/by-partuuid/{DATA.lower()}"
        self.check(
            "checked, then mounted without programs",
            self.recorded()
            == [
                f"e2fsck -p {device}",
                f"mount -t ext4 -o nosuid,nodev,noexec,noatime {device} {self.data}",
            ],
            self.recorded(),
        )
        kept = (self.data / "machine-id").read_text().strip()
        self.check(
            "a new ID on the data area, from the random UUID",
            kept == "4c1e5ad077a34b5e9d4e0f1e2d3c4b5a",
            kept,
        )
        self.check("systemd of the system gets it", self.machine_id() == kept)
        self.check(
            "nothing left beside them",
            sorted(p.name for p in self.data.iterdir()) == ["machine-id"],
        )

    def test_a_kept_machine_id_stays(self) -> None:
        (self.data / "machine-id").write_text(KEPT + "\n")
        self.check("the start goes on", self.start() == 0, self.output)
        self.check("the kept ID is the one of the system", self.machine_id() == KEPT)
        self.check(
            "and stays on the data area", (self.data / "machine-id").read_text() == KEPT + "\n"
        )

    def test_a_damaged_machine_id_is_made_anew(self) -> None:
        (self.data / "machine-id").write_text("")
        self.start()
        self.check(
            "a power cut that left it empty",
            self.machine_id() == "4c1e5ad077a34b5e9d4e0f1e2d3c4b5a",
        )

    def test_a_data_area_e2fsck_cannot_repair_is_not_mounted(self) -> None:
        self.check("the start goes on", self.start(CHECKED="4") == 0, self.output)
        self.check(
            "not mounted", not any(c.startswith("mount") for c in self.recorded()), self.recorded()
        )
        self.check(
            "no machine ID from it (systemd makes one for this start)",
            not (self.root / "run/machine-id").exists(),
        )
        self.check("said in the journal", "cannot repair (status 4)" in self.output, self.output)

    def test_repaired_is_mounted(self) -> None:
        self.start(CHECKED="1")
        self.check(
            "status 1: repaired, mounted",
            any(c.startswith("mount") for c in self.recorded()),
            self.recorded(),
        )

    def test_without_a_data_area_on_the_command_line(self) -> None:
        (self.root / "proc/cmdline").write_text("root=/dev/mapper/root quiet\n")
        self.check("the start goes on", self.start() == 0, self.output)
        self.check("nothing checked or mounted", self.recorded() == [], self.recorded())
        self.check("said in the journal", "no data area found" in self.output, self.output)

    def test_the_id_stays_out_of_the_journal(self) -> None:
        self.start()
        self.check("the output does not name it", "4c1e5ad0" not in self.output, self.output)
