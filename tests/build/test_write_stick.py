"""write-stick.sh: which disks it takes, the partition table it leaves, the files on ALUDRA.

The script runs against a file standing in for the stick. diskutil is a stand-in that answers
from files of the test. The partition table is checked by tests/build/gpt.py, not by the
script's own arithmetic.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from tests.build import gpt
from tests.build.script_case import WIFI, ScriptCase
from tests.lib.paths import REPO

GIB = 1024**3
STICK_BYTES = GIB + 64 * 1024**2  # just big enough: the system plus 1 GiB for photos
BUILT_FOR = 6 * GIB // gpt.SECTOR  # sectors of the disk the image was built for
SEALED_START = [(name, int(first)) for name, _, first, *_ in gpt.SEALED_LAYOUT]
USB_STICK = {
    "Device Identifier": "disk9",
    "Whole": "Yes",
    "Device / Media Name": "Beispiel Stick",
    "Protocol": "USB",
    "Disk Size": f"1.1 GB ({STICK_BYTES} Bytes) (exactly {STICK_BYTES // 512} 512-Byte-Units)",
    "Device Block Size": "512 Bytes",
    "Device Location": "External",
    "Removable Media": "Removable",
    "Virtual": "No",
}
# Answers like diskutil from the files disk9 and disk9s3 of the folder $DISKS. Erasing a volume
# creates the second and the folder it is mounted at. The partition is there from the start,
# without a volume, as on a stick just written.
DISKUTIL = """#!/bin/sh
echo "diskutil $*" >> "$CALLS"
case "$1" in
info) if [ -f "$DISKS/$2" ]; then cat "$DISKS/$2"
    elif [ "$2" = disk9s3 ] || [ "$2" = disk9s5 ]; then echo "Whole: No"
    else echo "Could not find disk: $2" >&2; exit 1; fi ;;
eraseVolume) mkdir -p "$VOLUME"
    printf 'Whole: No\\nVolume Name: %s\\nMount Point: %s\\n' "$3" "$VOLUME" > "$DISKS/$4" ;;
list) if [ -n "${SWAP:-}" ]; then cp "$SWAP" "$DISKS/disk9"; fi ;;  # SWAP: plugged in meanwhile
esac
exit 0
"""
# cksum -o 3 (CRC-32 of zip and GPT) is what macOS offers. GNU cksum has another option.
CKSUM = f"""#!{sys.executable}
import sys, zlib
data = sys.stdin.buffer.read()
print(zlib.crc32(data), len(data))
"""


def cksum_has_crc32() -> bool:
    """Tell whether the cksum of this machine knows -o 3 (macOS), otherwise a stand-in helps."""
    found = shutil.which("cksum")
    run = subprocess.run([found or "cksum", "-o", "3"], input=b"", capture_output=True, check=False)
    return found is not None and run.returncode == 0


class WriteStickCase(ScriptCase):
    """A project with a built stick image, a stick and its photo volume."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("id", "#!/bin/sh\necho 0\n")
        self.stand_in("diskutil", DISKUTIL)
        if not cksum_has_crc32():
            self.stand_in("cksum", CKSUM)
        self.disks = self.work / "disks"
        self.disks.mkdir()
        self.volume = self.work / "ALUDRA"
        self.stick = self.work / "stick"
        self.make_stick(STICK_BYTES)
        (self.project / "out").mkdir()
        gpt.stick_head(self.project / "out/stick-head.img", BUILT_FOR)
        sealed_head = self.project / "out/aludra-stick-head.img"
        gpt.stick_head(sealed_head, BUILT_FOR, gpt.SEALED_LAYOUT)
        source = (REPO / "write-stick.sh").read_text(encoding="utf-8")
        self.script = self.project / "write-stick.sh"
        self.script.write_text(source.replace("RAW=/dev/r$DISK", f"RAW={self.stick}"))

    def make_stick(self, size: int, **changes: str) -> None:
        """Plug in an empty stick of this size, described by diskutil with these changes."""
        with self.stick.open("wb") as stick:
            stick.truncate(size)
        described = {**USB_STICK, **changes}
        described["Disk Size"] = described["Disk Size"].replace(str(STICK_BYTES), str(size))
        text = "".join(f"   {name}: {value}\n" for name, value in described.items())
        (self.disks / "disk9").write_text(text)

    def write(self, *arguments: str, answer: str = "disk9\n") -> int:
        """Run the script for disk9 with this answer to its question."""
        return self.run_bash(
            self.script,
            "disk9",
            *arguments,
            answer=answer,
            DISKS=str(self.disks),
            VOLUME=str(self.volume),
        )

    def files(self) -> list[str]:
        return sorted(path.name for path in self.volume.iterdir())

    def untouched(self) -> bool:
        """Tell whether neither the start nor the end of the stick was written to."""
        with self.stick.open("rb") as stick:
            start = stick.read(4 << 20)
            stick.seek(-(1 << 20), 2)
            end = stick.read()
        return not any(start) and not any(end)


class TableTest(WriteStickCase):
    """The system lands on sticks of any size, with a valid table that fills the stick."""

    def test_table_is_moved_to_the_end_of_the_stick(self) -> None:
        status = self.write()
        self.check("the script succeeds", status == 0, self.output)
        try:
            table = gpt.read(self.stick)
        except gpt.TableError as error:
            self.check("primary and backup table are valid", False, str(error))
            return
        sectors = STICK_BYTES // gpt.SECTOR
        self.check(
            "the backup table lies in the last sectors of this stick, not of the built disk",
            table.backup_at == sectors - 1 and table.last_usable == sectors - 34,
            table,
        )
        names = [(name, first) for name, _, first, _ in table.partitions]
        fotos_end = table.partitions[-1][3]
        self.check(
            "boot, system and ALUDRA stay where the image put them, ALUDRA fills the rest",
            names == [("FRBOOT", 2048), ("FRROOT", 4096), ("ALUDRA", 6144)]
            and fotos_end == table.last_usable,
            table.partitions,
        )
        self.check("the protective MBR covers the stick", table.mbr_sectors == sectors - 1)
        head = (self.project / "out/stick-head.img").read_bytes()
        with self.stick.open("rb") as stick:
            written = stick.read(len(head))
        self.check(
            "boot and system partition are the image byte for byte",
            written[1 << 20 :] == head[1 << 20 :],
        )

    def test_a_big_stick(self) -> None:
        self.make_stick(64 * GIB)
        status = self.write()
        table = gpt.read(self.stick) if status == 0 else None
        self.check(
            "a stick bigger than the built disk: ALUDRA reaches its end",
            table is not None and table.partitions[-1][3] == 64 * GIB // 512 - 34,
            self.output,
        )


class SealedTest(WriteStickCase):
    """The sealed system: no room for system-b on the stick, ALUDRA is the fifth partition."""

    def test_the_sealed_head_and_its_photo_volume(self) -> None:
        status = self.write("sealed", "install")
        table = gpt.read(self.stick) if status == 0 else None
        names = [(name, first) for name, _, first, _ in table.partitions] if table else []
        self.check(
            "efi, system-a, the placeholder of system-b and data stay, ALUDRA fills the rest",
            names == SEALED_START
            and table is not None
            and table.partitions[-1][3] == table.last_usable,
            (self.output, names),
        )
        self.check(
            "ALUDRA is formatted under the name diskutil gives the fifth partition, and armed",
            "diskutil eraseVolume ExFAT ALUDRA disk9s5" in self.recorded()
            and self.files() == ["aludra-install.txt"],
            (self.recorded(), self.files()),
        )
        head = (self.project / "out/aludra-stick-head.img").read_bytes()
        with self.stick.open("rb") as stick:
            written = stick.read(len(head))
        self.check("the partitions are the sealed image", written[1 << 20 :] == head[1 << 20 :])

    def test_words_and_a_head_without_aludra_at_its_place(self) -> None:
        for words in (("sealed", "sealed"), ("install", "install"), ("sealed", "--yes")):
            status = self.write(*words)
            self.check(f"{words}: usage, nothing written", status != 0 and self.untouched())
        gpt.stick_head(self.project / "out/aludra-stick-head.img", BUILT_FOR)
        status = self.write("sealed")
        self.check(
            "a head whose fifth partition is not ALUDRA: stops before anything is written",
            status != 0 and self.untouched() and "is not ALUDRA" in self.output,
            self.output,
        )


class PhotoVolumeTest(WriteStickCase):
    """ALUDRA is formatted on a new stick and kept on one this script wrote before."""

    def test_new_stick_gets_aludra_and_a_second_run_keeps_it(self) -> None:
        status = self.write()
        erased = "diskutil eraseVolume ExFAT ALUDRA disk9s3" in self.recorded()
        self.check("a new stick: ALUDRA is formatted", status == 0 and erased, self.output)
        (self.volume / "foto.jpg").write_text("a photo")
        self.calls.write_text("")
        status = self.write()
        erased = any("eraseVolume" in call for call in self.recorded())
        self.check(
            "written again: ALUDRA keeps its photos",
            status == 0 and not erased and "foto.jpg" in self.files(),
            self.recorded(),
        )

    def test_aludra_somewhere_else_is_formatted(self) -> None:
        self.write()
        self.make_stick(STICK_BYTES + GIB)  # same name, other size: ALUDRA would end elsewhere
        self.calls.write_text("")
        status = self.write()
        self.check(
            "a volume ALUDRA at another place is formatted, not trusted",
            status == 0 and "diskutil eraseVolume ExFAT ALUDRA disk9s3" in self.recorded(),
            self.recorded(),
        )

    def test_files_on_the_photo_volume(self) -> None:
        status = self.write()
        self.check(
            "without a Wi-Fi file in the template folder: nothing but the volume",
            status == 0 and self.files() == [],
            (status, self.output),
        )
        self.personal_files()
        status = self.write()
        copied = (self.volume / "aludra-wifi.txt").read_text() == WIFI
        self.check("with a Wi-Fi file (own build): copied", status == 0 and copied, self.files())
        (self.volume / "aludra-wifi.txt").write_text("ssid=Anderes\n")
        self.write()
        kept = (self.volume / "aludra-wifi.txt").read_text() == "ssid=Anderes\n"
        self.check("a Wi-Fi file already on the stick stays as it is", kept)
        (self.volume / "aludra-wifi.txt").rename(self.volume / "wlan.txt")
        self.write()
        self.check("... also one under the old name", self.files() == ["wlan.txt"], self.files())

    def test_armed_stick(self) -> None:
        self.write()
        for left_over in ("aludra-installed.txt", "INSTALLIERT.txt", "INSTALLIEREN.txt"):
            (self.volume / left_over).write_text("left by an installation or an older stick\n")
        status = self.write()
        self.check(
            "without install: no trigger, the notes of an installation are gone",
            status == 0 and self.files() == [],
            (status, self.files()),
        )
        status = self.write("install")
        self.check(
            "with install: the trigger for the installer lies on the stick",
            status == 0 and self.files() == ["aludra-install.txt"],
            (status, self.files()),
        )

    def test_a_run_that_stops_halfway_leaves_no_trigger(self) -> None:
        self.write("install")
        self.stand_in("shasum", "#!/bin/sh\necho $$\n")  # what is read back differs
        status = self.write()
        self.check("the run without install stops", status != 0, self.output)
        self.check(
            "... and the trigger of the run before is gone all the same",
            self.files() == [],
            (self.files(), self.output),
        )


class RefusalTest(WriteStickCase):
    """Nothing is written to a disk that is not a USB stick, or without the typed name."""

    def refused(self, what: str, answer: str = "disk9\n", *arguments: str) -> None:
        status = self.write(*arguments, answer=answer)
        self.check(
            f"{what}: stops, nothing written",
            status != 0
            and self.untouched()
            and ("STOPPED" in self.output or "Usage" in self.output),
            (status, self.output),
        )

    def test_the_name_has_to_be_typed(self) -> None:
        self.refused("an empty answer", answer="")
        self.refused("answered yes instead of the name", answer="yes\n")
        self.refused("the name of another disk", answer="disk2\n")
        self.write()
        self.check(
            "the question shows name and size of the disk",
            "Beispiel Stick" in self.output and "1.1 GB" in self.output,
            self.output,
        )

    def test_disks_that_are_no_stick(self) -> None:
        cases = {
            "an internal disk": {"Device Location": "Internal"},
            "a disk not connected over USB": {"Protocol": "SATA"},
            "a fixed (not removable) disk": {"Removable Media": "Fixed"},
            "a disk image": {"Virtual": "Yes"},
            "a partition": {"Whole": "No"},
            "blocks of 4096 bytes": {"Device Block Size": "4096 Bytes"},
        }
        for what, changes in cases.items():
            self.make_stick(STICK_BYTES, **changes)
            self.refused(what)

    def test_too_small_and_missing_pieces(self) -> None:
        self.make_stick(GIB)
        self.refused("a stick without room for 1 GiB of photos")
        self.make_stick(STICK_BYTES)
        (self.disks / "disk9").unlink()
        self.refused("a disk that does not exist")
        self.check("... and says so", "there is no disk disk9" in self.output, self.output)
        self.make_stick(STICK_BYTES)
        self.stand_in("id", "#!/bin/sh\necho 501\n")
        self.refused("not started with sudo")
        self.stand_in("id", "#!/bin/sh\necho 0\n")
        self.refused("an unknown option", "disk9\n", "--yes")
        (self.project / "out/stick-head.img").unlink()
        self.refused("no image built")

    def test_another_disk_under_the_name_while_the_question_waits(self) -> None:
        swapped = {
            "an internal disk": {"Device Location": "Internal"},
            "another stick": {"Device / Media Name": "Anderer Stick"},
        }
        for what, changes in swapped.items():
            self.make_stick(STICK_BYTES, **changes)
            other = self.disks / "other"
            (self.disks / "disk9").replace(other)
            self.make_stick(STICK_BYTES)
            status = self.write_swapping(other)
            self.check(
                f"{what}: stops, nothing written", status != 0 and self.untouched(), self.output
            )

    def write_swapping(self, other: Path) -> int:
        """Run the script while `other` takes the place of disk9 as the question is shown."""
        return self.run_bash(
            self.script,
            "disk9",
            answer="disk9\n",
            DISKS=str(self.disks),
            VOLUME=str(self.volume),
            SWAP=str(other),
        )

    def test_a_disk_name_only(self) -> None:
        status = self.run_bash(self.script, "/dev/disk0", answer="/dev/disk0\n")
        self.check("a path instead of a disk name: usage, nothing written", status != 0)
        self.check("... and no diskutil call but the list", self.untouched(), self.recorded())
