"""aludra-install of the sealed system with a backup of the frame on the stick.

The imitated tablet of test_installer_sealed.py. aludra-backup announced its backup with
aludra-restore.txt and wrote it into aludra-backup/ with SHA256SUMS last. The installer
erases the tablet only after it found that backup whole and unchanged, and it erases no tablet
that holds Aludra without one. tar is a stand-in that notes its calls. The checksums are real.
"""

from __future__ import annotations

import hashlib

from tests.system.test_installer_sealed import SealedCase

# Notes each call, with how many bytes it was fed on standard input for --file=-.
FAKE_TAR = """#!/bin/sh
fed=""
case " $* " in *" --file=- "*) fed=" <$(wc -c | tr -d ' ') bytes>" ;; esac
echo "tar $*$fed" >> CALLS
"""
# The label of a partition of the imitated tablet: the file labels/<name> below the root.
FAKE_BLKID = '#!/bin/sh\nfor last; do :; done\ncat "LABELS/${last##*/}" 2>/dev/null\n'
WIPING = ("sfdisk", "mkfs.vfat", "mkfs.ext4", "dd")


class RestoreCase(SealedCase):
    """A stick with a backup of the frame, made as aludra-backup makes it."""

    def setUp(self) -> None:
        super().setUp()
        self.executable("bin/tar", FAKE_TAR.replace("CALLS", str(self.calls)))
        self.executable("bin/blkid", FAKE_BLKID.replace("LABELS", str(self.root / "labels")))
        self.backup = self.root / "card/aludra-backup"
        self.file("card/aludra-restore.txt", "Auf diesem Stick liegt eine Sicherung.\n")
        self.file("card/aludra-backup/data.tar.000", "the first part of the data area\n")
        self.file("card/aludra-backup/data.tar.001", "the second part\n")
        self.file("card/aludra-backup/device.tar", "machine ID, SSH keys, time zone\n")
        self.file(
            "card/aludra-backup/backup.txt", "format=1\nmade=2026-12-01T10:00:00Z\nbytes=48\n"
        )
        self.sums()

    def sums(self) -> None:
        """Write SHA256SUMS for every file of the backup, as aludra-backup does last."""
        lines = [
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
            for path in sorted(self.backup.iterdir())
            if path.name != "SHA256SUMS"
        ]
        (self.backup / "SHA256SUMS").write_text("".join(lines))

    def old_layout(self) -> None:
        """The tablet holds Aludra of the old layout: FRBOOTI and FRINTERN."""
        for number, label in ((1, "FRBOOTI"), (2, "FRINTERN")):
            self.file(f"dev/mmcblk0p{number}", "")
            self.file(f"labels/mmcblk0p{number}", label + "\n")

    def assert_nothing_erased(self, what: str) -> list[str]:
        """Install. Check that it stopped before the tablet was touched, and said so."""
        calls = self.install()
        touched = [call for call in calls if call.split()[0] in WIPING]
        self.check(f"{what}: nothing is wiped, formatted or copied", touched == [], touched)
        self.check(
            f"{what}: the screen reports the failure, the trigger stays",
            self.shown()[-1:] == ["install-failed.png"]
            and (self.root / "card/aludra-install.txt").exists()
            and "systemctl poweroff" not in calls,
            (self.shown(), calls),
        )
        return calls


class RestoreTest(RestoreCase):
    """A whole backup goes onto data instead of the settings of the stick, and is compared."""

    def test_the_backup_goes_onto_data(self) -> None:
        self.old_layout()
        calls = self.install()
        data = f"{self.root}/run/target-data"
        tars = [call for call in calls if call.startswith("tar ")]
        self.check(
            "both parts in one stream onto data, then device.tar, then both compared",
            tars
            == [
                f"tar --extract --file=- --directory={data} <48 bytes>",
                f"tar --extract --file={self.backup}/device.tar --directory={data}",
                f"tar --compare --file=- --directory={data} <48 bytes>",
                f"tar --compare --file={self.backup}/device.tar --directory={data}",
            ],
            tars,
        )
        wiped = calls.index(next(call for call in calls if call.startswith("sfdisk")))
        self.check("... after the tablet was partitioned", calls.index(tars[0]) > wiped, calls)
        self.check(
            "... and read back from the internal storage, not from the cache",
            (self.root / "drop_caches").read_text() == "3\n",
        )
        self.check(
            "not the settings of the stick: they would overwrite those of the frame",
            not (self.root / "run/target-data/configuration/settings.json").exists(),
        )
        self.check("done, the trigger is gone", self.shown()[-1:] == ["install-done.png"])
        self.check("... the backup stays on the stick", (self.backup / "SHA256SUMS").exists())

    def test_without_an_announcement_the_stick_settings(self) -> None:
        (self.root / "card/aludra-restore.txt").unlink()
        calls = self.install()
        self.check("no backup is read", not any(c.startswith("tar ") for c in calls), calls)
        settings = (self.root / "run/target-data/configuration/settings.json").read_text()
        self.check("the settings of the stick, as ever", settings == '{"brightness": 40}\n')


class BrokenBackupTest(RestoreCase):
    """An announced backup that is not whole or not unchanged erases nothing."""

    def test_a_changed_byte(self) -> None:
        (self.backup / "data.tar.001").write_text("the second part, changed\n")
        self.assert_nothing_erased("a part that differs from its checksum")

    def test_a_missing_part(self) -> None:
        (self.backup / "data.tar.001").unlink()
        self.assert_nothing_erased("a part that is missing")

    def test_a_part_not_listed(self) -> None:
        self.file("card/aludra-backup/data.tar.002", "a part of another backup\n")
        self.assert_nothing_erased("a part that SHA256SUMS does not name")

    def test_no_checksums(self) -> None:
        (self.backup / "SHA256SUMS").unlink()
        self.assert_nothing_erased("a backup that did not finish (no SHA256SUMS)")

    def test_no_backup_at_all(self) -> None:
        for path in self.backup.iterdir():
            path.unlink()
        self.backup.rmdir()
        self.assert_nothing_erased("announced, but the folder is gone")

    def test_another_format(self) -> None:
        self.file("card/aludra-backup/backup.txt", "format=2\nbytes=48\n")
        self.sums()
        self.assert_nothing_erased("a format this system does not read")

    def test_too_big_for_the_tablet(self) -> None:
        self.file("card/aludra-backup/backup.txt", "format=1\nbytes=99000000000\n")
        self.sums()
        self.assert_nothing_erased("more than the data area of the tablet takes")


class GuardTest(RestoreCase):
    """A tablet with Aludra on it is erased only with its backup or on the user's word."""

    def setUp(self) -> None:
        super().setUp()
        (self.root / "card/aludra-restore.txt").unlink()

    def test_the_old_layout_without_a_backup(self) -> None:
        self.old_layout()
        self.assert_nothing_erased("FRINTERN on the tablet, no backup")
        log = (self.root / "card/aludra-install-log.txt").read_text()
        self.check("the log says why", "the stick no backup of it" in log, log[-300:])

    def test_the_sealed_layout_without_a_backup(self) -> None:
        self.file("dev/mmcblk0p4", "")
        self.file("labels/mmcblk0p4", "data\n")
        self.assert_nothing_erased("data on the tablet, no backup")

    def test_the_user_allows_it(self) -> None:
        self.old_layout()
        self.file("card/aludra-no-backup.txt", "ja\n")
        calls = self.install()
        self.check("installed", self.shown()[-1:] == ["install-done.png"], (self.shown(), calls))

    def test_windows_needs_no_word(self) -> None:
        self.file("dev/mmcblk0p3", "")
        self.file("labels/mmcblk0p3", "Windows\n")
        self.install()
        self.check("installed", self.shown()[-1:] == ["install-done.png"], self.shown())
