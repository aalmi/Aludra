"""aludra-backup: which stick it takes, and that it stops before it touches the frame.

The whole run (save, compare, arm, BootNext) needs a frame, a stick and GNU tar: it runs in the
VM (build/vm-check.sh migration, docs/updates.md). Here the imitated device of
shell_case.py answers lsblk from a table of the test, and mount and systemctl note their calls.
"""

from __future__ import annotations

from tests.system.shell_case import ShellCase

# lsblk as the tool asks it: the drives with their transport, the name of each partition.
FAKE_LSBLK = """#!/bin/sh
case "$*" in
"-dno NAME,TRAN") cat DRIVES ;;
"-no PARTLABEL "*) for last; do :; done; cat "LABELS/${last##*/}" 2>/dev/null ;;
*) echo "" ;;
esac
"""
STICK = {1: "efi", 2: "system-a", 3: "system-b", 4: "data", 5: "ALUDRA"}
# A stick written before the photo volume was renamed to ALUDRA.
OLD_STICK = {**STICK, 5: "FOTOS"}
# A frame installed before the rename to Aludra: the tool reads it under its old name.
OLD_DATA = "/srv/fotablet"
FAKE_GETENT = """#!/bin/sh
case "$2" in fotablet) echo "$2:x:777:" ;; fotablet-plugin) echo "$2:x:778:" ;; esac
"""


class BackupToolCase(ShellCase):
    """A frame of the old layout with drives the test describes."""

    def setUp(self) -> None:
        super().setUp()
        for name in ("id", "efibootmgr"):
            self.executable(f"bin/{name}", "#!/bin/sh\necho 0\n")
        lsblk = FAKE_LSBLK.replace("DRIVES", str(self.root / "drives"))
        self.executable("bin/lsblk", lsblk.replace("LABELS", str(self.root / "labels")))
        self.executable("bin/findmnt", "#!/bin/sh\nexit 1\n")
        self.executable("bin/umount", "#!/bin/sh\n" + self.log)
        self.drives("mmcblk0 \n")
        old_data = {OLD_DATA: OLD_DATA.lstrip("/")}
        text = self.device_script("aludra-backup", **old_data).read_text(encoding="utf-8")
        text = text.replace('[ -b "$device" ]', '[ -e "$device" ]')
        text = text.replace('"/dev/', f'"{self.root}/dev/')
        self.tool = self.executable("aludra-backup", text)

    def drives(self, table: str) -> None:
        (self.root / "drives").write_text(table)

    def stick(self, name: str, labels: dict[int, str] = STICK) -> None:
        """Plug in a drive whose partitions carry these names."""
        (self.root / "dev").mkdir(exist_ok=True)
        (self.root / "labels").mkdir(exist_ok=True)
        for number, label in labels.items():
            (self.root / f"dev/{name}{number}").write_text("")
            (self.root / f"labels/{name}{number}").write_text(label + "\n")

    def can_restore(self) -> None:
        """The system of the stick reads backups of the format of the tool."""
        env = self.root / "run/aludra-backup/system/usr/local/share/aludra/sealed.env"
        env.parent.mkdir(parents=True, exist_ok=True)
        env.write_text("SYSTEM_BYTES=1\nHASH_OFFSET=1\nBACKUP_FORMAT=1\n")

    def refused(self, what: str, said: str) -> None:
        """Run the tool. Check that it stopped with this message before the frame was touched."""
        result = self.run_script(self.tool)
        calls = self.recorded()
        self.check(f"{what}: stops", result.returncode != 0, result.stdout)
        self.check(f"{what}: says why", said in result.stdout, result.stdout)
        self.check(
            f"{what}: the frame runs on, nothing of the stick is opened for writing",
            not any(c.startswith("systemctl stop") or "rw," in c for c in calls),
            calls,
        )


class StickChoiceTest(BackupToolCase):
    """Only one stick of the sealed system, and only one that can put the backup back."""

    def test_no_stick(self) -> None:
        self.refused("no USB drive", "no stick of the sealed system")
        self.drives("mmcblk0 \nsda usb\n")
        self.stick("sda", {1: "FRBOOT", 2: "FRINTERN", 3: "FOTOS"})
        self.refused("a stick of the old layout", "no stick of the sealed system")

    def test_a_drive_that_is_not_usb(self) -> None:
        self.drives("mmcblk0 \nmmcblk1 \n")
        self.stick("mmcblk1p")
        self.refused("an SD card with the same partitions", "no stick of the sealed system")

    def test_two_sticks(self) -> None:
        self.drives("sda usb\nsdb usb\n")
        self.stick("sda")
        self.stick("sdb")
        self.refused("two sticks", "two sticks of the sealed system")

    def test_a_stick_that_cannot_put_it_back(self) -> None:
        self.drives("sda usb\n")
        self.stick("sda")
        self.refused("a stick of a build before the backup", "cannot put back a backup")

    def test_not_root_and_unknown_words(self) -> None:
        self.executable("bin/id", "#!/bin/sh\necho 1000\n")
        self.refused("not root", "run it as root")
        self.executable("bin/id", "#!/bin/sh\necho 0\n")
        result = self.run_script(self.tool, "--yes")
        self.check("an unknown word: usage", "usage: aludra-backup" in result.stdout)

    def test_the_stick_is_found(self) -> None:
        for what, labels in (("ALUDRA", STICK), ("FOTOS, written before the rename", OLD_STICK)):
            self.drives("mmcblk0 \nsda usb\n")
            self.stick("sda", labels)
            self.can_restore()
            self.executable("bin/systemctl", "#!/bin/sh\n" + self.log + "exit 1\n")
            result = self.run_script(self.tool)
            calls = self.recorded()
            self.check(
                f"the stick with {what} is taken, its system read only, then the frame stops",
                "stick: " in result.stdout
                and any(c.startswith("mount -t ext4 -o ro,") for c in calls)
                and any(c.startswith("systemctl stop") for c in calls),
                (result.stdout, calls),
            )
            self.calls.write_text("")

    def test_a_photo_volume_of_another_name(self) -> None:
        self.drives("mmcblk0 \nsda usb\n")
        self.stick("sda", {**STICK, 5: "ANDERES"})
        self.refused("partition 5 of another name", "no stick of the sealed system")

    def test_a_frame_from_before_the_rename(self) -> None:
        (self.root / "srv/aludra").rmdir()
        (self.root / "srv/fotablet").mkdir()
        self.executable("bin/getent", FAKE_GETENT)
        self.drives("mmcblk0 \nsda usb\n")
        self.stick("sda")
        self.can_restore()
        self.executable("bin/systemctl", "#!/bin/sh\n" + self.log + "exit 1\n")
        result = self.run_script(self.tool)
        stopped = "systemctl stop fotablet-display.service fotablet.service fotablet-card.service"
        self.check(
            "the units of the old name stop, the stick is read under the name of today",
            stopped in self.recorded() and "before the rename" in result.stdout,
            (result.stdout, self.recorded()),
        )
        owners = (self.root / "run/aludra-backup/owners").read_text()
        groups = (self.root / "run/aludra-backup/groups").read_text()
        self.check(
            "its users and groups are saved under the names of today, with their numbers",
            owners == groups == "fotablet aludra:777\nfotablet-plugin aludra-plugin:778\n",
            (owners, groups),
        )

    def test_a_frame_of_today_maps_no_owner(self) -> None:
        self.drives("mmcblk0 \nsda usb\n")
        self.stick("sda")
        self.can_restore()
        self.executable("bin/systemctl", "#!/bin/sh\n" + self.log + "exit 1\n")
        result = self.run_script(self.tool)
        stopped = "systemctl stop aludra-display.service aludra.service aludra-card.service"
        self.check(
            "the units of today stop and no map is written",
            stopped in self.recorded() and not (self.root / "run/aludra-backup/owners").exists(),
            (result.stdout, self.recorded()),
        )
