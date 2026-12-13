"""aludra-install: what the installed copy gets of its own, and what it never does again.

The imitated tablet of test_installer.py. Here the parts that make the copy a device of its own
(host keys, no installer), the entries of the firmware and the files written onto the stick.
"""

from __future__ import annotations

from tests.system.test_installer import InstallerCase

UNITS = "run/target/etc/systemd/system"
# Firmware that knows two entries of earlier installations besides Windows and the stick, and
# two from before the rename to Aludra (0007 and 0008, under the old name).
ENTRIES = """BootCurrent: 0002
BootOrder: 0004,0000,0002,0003
Boot0000* Windows Boot Manager\tHD(1,GPT,0a0b)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)
Boot0002* UEFI: USB Stick\tPciRoot(0x0)/USB(0x2,0x0)
Boot0003* Aludra\tHD(1,GPT,1c1d)/File(\\EFI\\BOOT\\BOOTIA32.EFI)
Boot0004* Aludra
Boot0005* Aludra old
Boot0006* Aludra Stick\tHD(1,GPT,5e5f)/File(\\EFI\\BOOT\\BOOTIA32.EFI)
Boot0007* Fotablet\tHD(1,GPT,7a7b)/File(\\EFI\\BOOT\\BOOTIA32.EFI)
Boot0008* Fotablet Stick\tHD(1,GPT,8a8b)/File(\\EFI\\BOOT\\BOOTIA32.EFI)
"""


class InstalledCopyTest(InstallerCase):
    """The copy is a tablet of its own that boots into the frame, whatever card is put in."""

    def test_the_copy_has_host_keys_of_its_own(self) -> None:
        calls = self.install()
        target = self.root / "run/target"
        self.check(
            "the keys are made in the copy while it is writable",
            f"ssh-keygen -A -f {target}" in calls,
            calls,
        )
        keys = sorted(path.name for path in (target / "etc/ssh").glob("ssh_host_*_key"))
        self.check("... all three kinds", len(keys) == 3, keys)
        made = calls.index(f"ssh-keygen -A -f {target}")
        # The sync after the copy is compared (verify_copy) comes first, then the one of the
        # start image read back (read_back). The next one is that of aludra-write-protection,
        # which closes the copy.
        compared = next(index for index, call in enumerate(calls) if "--dry-run" in call)
        syncs = [i for i, call in enumerate(calls) if call.startswith("sync") and i > compared]
        protected = syncs[1] if len(syncs) > 1 else -1
        self.check("... before the copy is write-protected", made < protected, calls)

    def test_the_copy_never_installs(self) -> None:
        self.install()
        wanted = self.root / UNITS / "multi-user.target.wants/aludra-install.service"
        self.check("the installer is not enabled in the copy", not wanted.is_symlink())
        drop_in = self.root / UNITS / "aludra-display.service.d/installed.conf"
        lines = drop_in.read_text().splitlines() if drop_in.exists() else []
        self.check(
            "the display of the copy starts with a trigger on the card as well",
            lines[1:] == ["[Unit]", "ConditionPathExists="],
            lines,
        )

    def test_entries_of_earlier_installations_go(self) -> None:
        (self.root / "efi-entries").write_text(ENTRIES)
        calls = [call for call in self.install() if call.startswith("efibootmgr")]
        self.check(
            "the entries named Aludra, of aludra-backup and of the old name go, then one is made",
            calls[1:]
            == [
                "efibootmgr -q -b 0003 -B",
                "efibootmgr -q -b 0004 -B",
                "efibootmgr -q -b 0006 -B",
                "efibootmgr -q -b 0007 -B",
                "efibootmgr -q -b 0008 -B",
                calls[-1],
            ]
            and calls[-1].startswith("efibootmgr -c "),
            calls,
        )

    def test_a_tablet_that_is_not_the_target_is_told_at_once(self) -> None:
        (self.root / "start-disk").write_text("mmcblk0\n")  # started from the internal storage
        calls = self.install()
        self.check(
            "no countdown: the failure is shown at once",
            self.shown() == ["install-failed.png"] and "sleep 30" not in calls,
            (self.shown(), calls),
        )


class StickFilesTest(InstallerCase):
    """What the installer writes onto the stick is written beside it first, then renamed."""

    def test_log_and_note_replace_a_link_instead_of_following_it(self) -> None:
        elsewhere = self.root / "elsewhere"
        elsewhere.write_text("not to be touched\n")
        for name in ("aludra-install-log.txt", "aludra-installed.txt"):
            (self.root / "card" / name).symlink_to(elsewhere)
        calls = self.install()
        self.check("the frame's file is untouched", elsewhere.read_text() == "not to be touched\n")
        card = self.root / "card"
        names = ["aludra-install-log.txt", "aludra-installed.txt"]
        self.check(
            "both are files of their own now", not any((card / name).is_symlink() for name in names)
        )
        self.check(
            "... with their content",
            "Installed on" in (card / "aludra-installed.txt").read_text(),
        )
        left = sorted(path.name for path in card.iterdir())
        self.check("nothing half-written stays", left == names, left)
        opened = [call for call in calls if call.startswith("mount -o remount")]
        options = ",nosuid,nodev,noexec,nosymfollow /media/card"
        self.check(
            "the card is opened for writing with the options it was mounted with",
            bool(opened) and all(call.endswith(options) for call in opened),
            opened,
        )
