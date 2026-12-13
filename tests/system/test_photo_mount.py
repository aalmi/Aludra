"""aludra-mount-card: which drive becomes the photo card, and how long it waits.

The drives of the imitated tablet are a table (name, type, file system, parent, label). The
stand-ins for lsblk and blkid answer from it, and /sys/class/block is built from it.
"""

from __future__ import annotations

from tests.system.shell_case import ShellCase

# The tablet without a card: internal storage with its boot areas, and what the system adds.
SYSTEM = """\
mmcblk1 disk - - -
mmcblk1p1 part vfat mmcblk1 FRBOOTI
mmcblk1p2 part ext4 mmcblk1 FRINTERN
mmcblk1p3 part vfat mmcblk1 DATEN
mmcblk1boot0 disk - - -
mmcblk1boot1 disk - - -
loop0 loop - - -
zram0 disk - - -
"""
CARD_UNREADABLE = "mmcblk2 disk - - -\n"
CARD = "mmcblk2 disk - - -\nmmcblk2p1 part vfat mmcblk2 URLAUB\n"
# Like the real programs: an empty column is empty (so the columns after it move), and
# blkid lists the drives with a label in no fixed order (here: the last of the table first).
FAKE_LSBLK = """#!/bin/sh
if [ "$1" = -no ]; then
    awk -v name="${3##*/}" '$1 == name && $4 != "-" { print $4 }' TABLE
else
    awk '{ gsub(/(^| )-/, " "); print }' TABLE
fi
"""
FAKE_BLKID = """#!/bin/sh
if [ "$2" = device ]; then
    echo "blkid $*" >> CALLS
    awk -v label="${4#LABEL=}" '$5 == label { print "/dev/" $1 }' TABLE | sort -r
else
    awk -v name="${5##*/}" -v column="$4" \\
        '$1 == name { value = column == "LABEL" ? $5 : $3; if (value != "-") print value }' TABLE
fi
"""
# A drive that turns up while the script waits: the prepared table replaces the current one.
FAKE_SLEEP = """#!/bin/sh
echo "sleep $*" >> CALLS
if [ -e TABLE.later ]; then mv TABLE.later TABLE; fi
"""
CARD_MOUNT = ["mount -o ro,nosuid,nodev,noexec,nosymfollow /dev/mmcblk2p1 /media/card"]
# Started from the stick before the installation: the built-in storage still holds Windows.
STICK = """\
sda disk - - -
sda1 part vfat sda FRBOOT
sda2 part ext4 sda FRINTERN
mmcblk1 disk - - -
mmcblk1p1 part vfat mmcblk1 SYSTEM
mmcblk1p3 part ntfs mmcblk1 Windows
"""

# The names of photo volumes in pairs: ALUDRA, and FOTOS of sticks written before the rename.
PAIRS = (("ALUDRA", "ALUDRA"), ("FOTOS", "ALUDRA"), ("ALUDRA", "FOTOS"))


class PhotoMountTest(ShellCase):
    """The script waits for a card only while there is a drive to wait for."""

    def setUp(self) -> None:
        super().setUp()
        self.table = self.root / "drives"
        stand_ins = {
            "lsblk": FAKE_LSBLK,
            "blkid": FAKE_BLKID,
            "sleep": FAKE_SLEEP,
            "findmnt": "#!/bin/sh\necho /dev/mmcblk1p2\n",
            "mountpoint": "#!/bin/sh\nexit 1\n",
        }
        for name, body in stand_ins.items():
            placed = body.replace("TABLE", str(self.table)).replace("CALLS", str(self.calls))
            self.executable(f"bin/{name}", placed)
        places = {"/proc/uptime": "uptime"}
        self.script = self.device_script("aludra-mount-card", **places)

    def drives(self, table: str, empty: str = "", built_in: str = "mmcblk1") -> None:
        """Set the drives the tablet has. `empty` names one without a medium (size 0).

        `built_in` is the eMMC storage of the tablet (its device type MMC), the others are SD
        cards or sticks.
        """
        self.table.write_text(table)
        for line in table.splitlines():
            name, kind = line.split()[:2]
            folder = self.root / "sys/class/block" / name
            folder.mkdir(parents=True, exist_ok=True)
            if kind == "disk" and name.startswith("mmcblk"):
                (folder / "device").mkdir(exist_ok=True)
                (folder / "device/type").write_text("MMC\n" if name == built_in else "SD\n")
            (folder / "size").write_text("0\n" if name == empty else "15523840\n")
            if kind == "part":
                (folder / "partition").write_text("1\n")

    def start(self, uptime: int = 8) -> tuple[str, int, int, list[str]]:
        """Run the script. Return its output, the looks for a drive, the waits and the mounts."""
        self.calls.write_text("")
        version = self.root / "run/aludra/card.version"
        version.unlink(missing_ok=True)
        (self.root / "uptime").write_text(f"{uptime}.50 3.20\n")
        result = self.run_script(self.script)
        self.check("the script ends without an error", result.returncode == 0, result)
        self.check("the version file is written", version.exists(), result)
        calls = self.recorded()
        looks = calls.count("blkid -o device -t LABEL=ALUDRA")
        mounts = [call for call in calls if call.startswith("mount ")]
        return result.stdout, looks, calls.count("sleep 1"), mounts

    def test_no_foreign_drive(self) -> None:
        self.drives(SYSTEM)
        output, looks, waits, mounts = self.start()
        self.check(
            "no card after switching on: two looks, one second waited",
            (looks, waits) == (2, 1),
            (looks, waits),
        )
        self.check(
            "... no photo card, and the system drive is not mounted",
            "No photo card found" in output and mounts == [],
            (output, mounts),
        )
        self.drives(SYSTEM + "sda disk - - -\n", empty="sda")
        _, looks, waits, _ = self.start()
        self.check("an empty card reader does not count", (looks, waits) == (2, 1), (looks, waits))
        self.drives(SYSTEM)
        _, looks, waits, _ = self.start(uptime=600)
        self.check("later without a card: just as short", (looks, waits) == (2, 1), (looks, waits))

    def test_drive_without_known_file_system(self) -> None:
        self.drives(SYSTEM + CARD_UNREADABLE)
        output, looks, waits, mounts = self.start()
        self.check(
            "a card without a known file system after switching on: 15 looks",
            looks == 15 and waits == 14,
            (looks, waits),
        )
        self.check(
            "... then no photo card, nothing mounted",
            "No photo card found" in output and mounts == [],
            (output, mounts),
        )
        _, looks, waits, _ = self.start(uptime=600)
        self.check("later: 4 looks", looks == 4 and waits == 3, (looks, waits))

    def test_card_is_mounted_at_once(self) -> None:
        self.drives(SYSTEM + CARD)
        output, looks, waits, mounts = self.start()
        self.check(
            "a card with a file system: mounted read-only at once, no waiting",
            mounts == CARD_MOUNT and (looks, waits) == (1, 0),
            (mounts, looks, waits),
        )
        self.check("... and reported", "Photo card: /dev/mmcblk2p1 (vfat)" in output, output)
        self.drives(SYSTEM + "sda disk ntfs - -\n")
        _, _, waits, mounts = self.start()
        self.check(
            "a stick without a partition table, with NTFS",
            mounts == ["mount -t ntfs3 -o ro,nosuid,nodev,noexec,nosymfollow /dev/sda /media/card"]
            and waits == 0,
            (mounts, waits),
        )
        for label in ("ALUDRA", "FOTOS"):
            self.drives(SYSTEM + CARD + f"sda disk - - -\nsda1 part exfat sda {label}\n")
            _, _, _, mounts = self.start()
            self.check(
                f"a drive with the name {label} comes first",
                mounts == ["mount -o ro,nosuid,nodev,noexec,nosymfollow /dev/sda1 /media/card"],
                mounts,
            )

    def test_two_labelled_drives(self) -> None:
        for card_label, stick_label in PAIRS:
            card = f"mmcblk2 disk - - -\nmmcblk2p1 part vfat mmcblk2 {card_label}\n"
            stick = f"sdb disk - - -\nsdb1 part exfat sdb {stick_label}\n"
            self.drives(SYSTEM + card + stick)
            _, _, _, mounts = self.start()
            self.check(
                f"{card_label} on a card, {stick_label} on a stick: the first by name",
                mounts == CARD_MOUNT,
                mounts,
            )

    def test_started_from_the_stick(self) -> None:
        self.executable("bin/findmnt", "#!/bin/sh\necho /dev/sda2\n")
        for own, other in PAIRS:
            card = f"mmcblk2 disk - - -\nmmcblk2p1 part vfat mmcblk2 {other}\n"
            own_volume = STICK.replace("sda1 part vfat sda FRBOOT", f"sda1 part vfat sda {own}")
            self.drives(own_volume + card)
            _, _, _, mounts = self.start()
            self.check(
                f"started from the stick: its own {own} (with the trigger), not {other} on a card",
                mounts == ["mount -o ro,nosuid,nodev,noexec,nosymfollow /dev/sda1 /media/card"],
                mounts,
            )

    def test_system_partition_named_aludra_is_no_card(self) -> None:
        self.executable("bin/findmnt", "#!/bin/sh\necho /dev/sda2\n")
        sealed = STICK.replace("sda2 part ext4 sda FRINTERN", "sda2 part ext4 sda aludra")
        self.drives(sealed + "sda5 part exfat sda ALUDRA\n")
        _, _, _, mounts = self.start()
        self.check(
            "the sealed stick: its photo volume ALUDRA, not its system partition aludra",
            mounts == ["mount -o ro,nosuid,nodev,noexec,nosymfollow /dev/sda5 /media/card"],
            mounts,
        )
        self.drives(sealed)
        output, _, _, mounts = self.start()
        self.check(
            "without the photo volume the system partition aludra is not taken either",
            mounts == [] and "No photo card found" in output,
            (output, mounts),
        )

    def test_card_turns_up_while_waiting(self) -> None:
        self.drives(SYSTEM)
        (self.root / "drives.later").write_text(SYSTEM + CARD)
        _, looks, waits, mounts = self.start()
        self.check(
            "the card reports during the short wait: mounted at the second look",
            mounts == CARD_MOUNT and (looks, waits) == (2, 1),
            (mounts, looks, waits),
        )
        self.drives(SYSTEM + CARD_UNREADABLE)
        (self.root / "drives.later").write_text(SYSTEM + CARD)
        _, looks, waits, mounts = self.start()
        self.check(
            "the file system is recognised while waiting: mounted",
            mounts == CARD_MOUNT and (looks, waits) == (2, 1),
            (mounts, looks, waits),
        )

    def test_the_built_in_storage_is_no_photo_card(self) -> None:
        self.executable("bin/findmnt", "#!/bin/sh\necho /dev/sda2\n")
        self.drives(STICK)
        output, looks, waits, mounts = self.start()
        self.check(
            "started from the stick: Windows on the built-in storage is not mounted",
            "No photo card found" in output and mounts == [],
            (output, mounts),
        )
        self.check("... and not waited for as a card", (looks, waits) == (2, 1), (looks, waits))
        self.drives(STICK + CARD)
        _, _, _, mounts = self.start()
        self.check("a card beside it is mounted", mounts == CARD_MOUNT, mounts)

    def test_a_card_that_cannot_be_mounted_is_not_reported_as_mounted(self) -> None:
        self.executable("bin/mount", "#!/bin/sh\n" + self.log + "exit 32\n")
        self.drives(SYSTEM + CARD)
        output, _, _, mounts = self.start()
        self.check("it was tried", mounts == CARD_MOUNT, mounts)
        self.check(
            "the log says that it failed, not that the card is there",
            "could not be mounted" in output
            and "Photo card: /dev/mmcblk2p1 (vfat)\n" not in output,
            output,
        )
