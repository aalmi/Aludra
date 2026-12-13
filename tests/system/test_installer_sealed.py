"""aludra-install from the stick of the sealed system: the four partitions of the tablet.

The same imitated tablet as test_installer.py, started from a stick with the sealed system
(sealed.env in the image, the kernel arguments GRUB gives it).
"""

from __future__ import annotations

import json

from tests.system.test_installer import STORED_WIFI, WIFI, InstallerCase

ROOT_HASH = "0123456789abcdef" * 4
SLOT = "F07A5EA1-0002-4000-8000-000000000002"
SYSTEM_BYTES = 3246391296
COMMAND_LINE = (
    f"BOOT_IMAGE=/boot/vmlinuz root=/dev/mapper/root ro roothash={ROOT_HASH}"
    f" systemd.verity_root_data=PARTUUID={SLOT} systemd.verity_root_hash=PARTUUID={SLOT}"
    " aludra.data=PARTUUID=f07a5ea1-0004-4000-8000-000000000004 aludra.stick quiet\n"
)
# Four partitions instead of two.
FAKE_SFDISK = '#!/bin/sh\necho "sfdisk $*" >> CALLS\ncat >> CALLS\nfor last; do :; done\n'
FAKE_SFDISK += 'for n in 1 2 3 4; do touch "${last}p$n"; done\n'
NAMES = ("name=efi", "name=system-a", "name=system-b", "name=data")


class SealedCase(InstallerCase):
    """The stick of the sealed system in the imitated tablet."""

    def setUp(self) -> None:
        super().setUp()
        sealed_env = f"SYSTEM_BYTES={SYSTEM_BYTES}\nHASH_OFFSET=3221225472\nBACKUP_FORMAT=1\n"
        self.file("share/sealed.env", sealed_env)
        for name in ("bootia32.efi", "bootx64.efi"):
            self.file(f"share/efi/{name}", f"GRUB of the sealed system ({name})")
        self.file("cmdline", COMMAND_LINE)
        self.file(f"dev/disk/by-partuuid/{SLOT.lower()}", "the system of the stick")
        self.file("srv/aludra/configuration/settings.json", '{"brightness": 40}\n')
        self.file("srv/aludra/machine-id", "of the stick\n")
        for name in ("dd", "cmp"):
            self.executable(f"bin/{name}", "#!/bin/sh\n" + self.log)
        self.executable("bin/sfdisk", FAKE_SFDISK.replace("CALLS", str(self.calls)))


class SealedInstallationTest(SealedCase):
    """The system goes over block by block, the data area starts with the settings only."""

    def test_the_tablet_gets_the_four_partitions(self) -> None:
        calls = self.install()
        table = [line for line in calls if line.startswith(("start=", "size=", "type="))]
        self.check(
            "efi, system-a, system-b, data",
            [n for n in NAMES if any(n in line for line in table)] == list(NAMES),
            table,
        )
        self.check(
            "no UUID of the stick: each partition gets a new one",
            not any("uuid=" in line for line in table),
            table,
        )
        self.check(
            "the data area takes the rest",
            table[-1].startswith("type=") and "size=" not in table[-1],
            table,
        )
        self.check(
            "nothing of the old kind",
            not any(c.startswith(("rsync", "ssh-keygen")) for c in calls),
            calls,
        )

    def test_the_system_is_copied_as_it_is_and_read_back(self) -> None:
        calls = self.install()
        source = f"{self.root}/dev/disk/by-partuuid/{SLOT.lower()}"
        copied = [c for c in calls if c.startswith("dd ")]
        self.check(
            "the partition of the running system onto system-a, as long as the system is",
            copied
            == [
                f"dd if={source} of={self.root}/dev/mmcblk0p2 bs=1M iflag=count_bytes"
                f" count={SYSTEM_BYTES} conv=fsync"
            ],
            copied,
        )
        compared = [c for c in calls if c.startswith("cmp ")]
        self.check(
            "... and compared with what the internal storage gives back",
            compared[:1] == [f"cmp -n {SYSTEM_BYTES} {source} {self.root}/dev/mmcblk0p2"],
            compared,
        )

    def test_the_data_area_starts_with_the_settings_and_the_wifi(self) -> None:
        self.file("card/aludra-wifi.txt", WIFI)
        self.install()
        data = self.root / "run/target-data"
        self.check(
            "the settings of the stick",
            (data / "configuration/settings.json").read_text() == '{"brightness": 40}\n',
        )
        secrets = json.loads((data / "configuration/secrets.json").read_text())
        self.check("the Wi-Fi of the card", secrets.get("wifi") == STORED_WIFI, secrets)
        self.check(
            "no machine ID of the stick: the tablet makes its own",
            not (data / "machine-id").exists(),
        )
        self.check(
            "the configuration is root's alone",
            (data / "configuration").stat().st_mode & 0o777 == 0o700,
        )

    def test_grub_and_the_root_hash_on_the_efi_partition(self) -> None:
        self.install()
        esp = self.root / "run/target-esp/EFI"
        self.check(
            "GRUB of the sealed system, also where the firmware looks for Windows",
            (esp / "BOOT/BOOTIA32.EFI").read_text() == "GRUB of the sealed system (bootia32.efi)"
            and (esp / "Microsoft/Boot/bootmgfw.efi").read_text()
            == "GRUB of the sealed system (bootia32.efi)",
        )
        block = (esp / "BOOT/grubenv").read_bytes()
        lines = block.decode().rstrip("#").splitlines()
        self.check("an environment block of GRUB: 1024 bytes", len(block) == 1024, len(block))
        self.check(
            "... slot A good with the root hash of the copied system, slot B empty, no stick",
            lines
            == [
                "# GRUB Environment Block",
                "ORDER=A B",
                "A_OK=1",
                "A_TRY=0",
                "B_OK=0",
                "B_TRY=0",
                f"A_ROOTHASH={ROOT_HASH}",
            ],
            lines,
        )

    def test_the_end_is_the_same_as_ever(self) -> None:
        calls = self.install()
        self.check("done", self.shown()[-1:] == ["install-done.png"], self.shown())
        self.check("the trigger is gone", not (self.root / "card/aludra-install.txt").exists())
        self.check("switched off", "systemctl poweroff" in calls, calls)


class SealedRefusalTest(SealedCase):
    """What the stick of the sealed system refuses, before the countdown and before any wiping."""

    def test_storage_too_small_for_two_slots(self) -> None:
        (self.root / "size").write_text("8000000000\n")
        self.assert_untouched("8 GB")

    def test_a_root_hash_that_is_none(self) -> None:
        self.file("cmdline", COMMAND_LINE.replace(ROOT_HASH, "f00"))
        self.assert_untouched("no root hash")

    def test_a_system_partition_that_is_not_there(self) -> None:
        (self.root / f"dev/disk/by-partuuid/{SLOT.lower()}").unlink()
        self.assert_untouched("no system partition")

    def test_started_from_the_internal_storage_through_verity(self) -> None:
        """The root is a mapping over a partition of the internal storage, not the stick."""
        self.executable("bin/findmnt", "#!/bin/sh\necho /dev/mapper/root\n")
        lsblk = (
            '#!/bin/sh\ncase "$3" in /dev/mapper/root) echo mmcblk0p2 ;; *) echo mmcblk0 ;; esac\n'
        )
        self.executable("bin/lsblk", lsblk)
        self.file("sys/class/block/mmcblk0p2/partition", "2\n")
        self.file("dev/mmcblk0p2", "")
        self.assert_untouched("the running system")


class StickThroughVerityTest(SealedCase):
    """lsblk names no parent of the mapping of dm-verity: the stick is found through sysfs."""

    def test_the_drive_below_the_mapping(self) -> None:
        mapping = self.root / "dev/mapper/root"
        mapping.parent.mkdir(parents=True)
        self.file("dev/dm-0", "")
        mapping.symlink_to(self.root / "dev/dm-0")
        self.executable("bin/findmnt", f"#!/bin/sh\necho {mapping}\n")
        lsblk = '#!/bin/sh\ncase "$3" in */mapper/root) ;; */sda2) echo sda ;; esac\n'
        self.executable("bin/lsblk", lsblk)
        (self.root / "sys/class/block/dm-0/slaves/sda2").mkdir(parents=True)
        self.file("sys/class/block/sda2/partition", "2\n")
        self.install()
        self.check(
            "the stick (sda) is the start medium, the tablet is installed",
            self.shown()[-1:] == ["install-done.png"],
            (self.shown(), (self.root / "card/aludra-install-log.txt").read_text()[-500:]),
        )
