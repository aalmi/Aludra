"""aludra-install: the copy is read back before the tablet relies on it, and the stick is closed.

Also: the start medium has to be named before a target counts as another drive, and the service
of the frame is stopped first.

The imitated tablet of test_installer.py. rsync is the stand-in there, which notes its call.
"""

from __future__ import annotations

from tests.system.test_installer import FAKE_RSYNC, InstallerCase

CARD_OPTIONS = "nosuid,nodev,noexec,nosymfollow /media/card"
# The stand-in rsync, but the comparison finds a file that differs.
DIFFERING_RSYNC = (
    '#!/bin/sh\ncase " $* " in *" --dry-run "*) echo ">fc.T...... usr/bin/python3" ;; esac\n'
    + FAKE_RSYNC.split("\n", 1)[1]
)


class VerifyTest(InstallerCase):
    """The programs on the internal storage are compared with the stick, from the storage itself."""

    def test_the_copy_is_compared(self) -> None:
        calls = self.install()
        copies = [call for call in calls if call.startswith("rsync ")]
        self.check("copied, then compared", len(copies) == 2, copies)
        compared = copies[-1].replace(str(self.root), "") if copies else ""
        self.check(
            "/usr and /boot by their content, without changing anything",
            compared
            == "rsync -aHAXx --checksum --dry-run --itemize-changes /usr /boot /run/target/",
            compared,
        )
        between = calls[calls.index(copies[0]) + 1 : calls.index(copies[-1])] if copies else []
        self.check("... after everything is written", "sync " in between, calls)
        self.check(
            "... and read from the storage, not from the cache",
            (self.root / "drop_caches").read_text() == "3\n",
        )
        self.check("the installation goes on", "systemctl poweroff" in calls, calls)

    def test_a_difference_is_a_failed_installation(self) -> None:
        body = DIFFERING_RSYNC.replace("CALLS", str(self.calls)).replace("STICK_ID", "0" * 32)
        self.executable("bin/rsync", body)
        calls = self.install()
        later = [call for call in calls if call.split()[0] == "efibootmgr"]
        self.check("no boot loader after a copy that differs", later == [], later)
        self.check(
            "... the failure is shown instead of switching off",
            self.shown()[-1:] == ["install-failed.png"] and "systemctl poweroff" not in calls,
            (self.shown(), calls),
        )
        log = (self.root / "card/aludra-install-log.txt").read_text()
        self.check("the log names what differs", "usr/bin/python3" in log, log[-400:])


class ReadBackTest(InstallerCase):
    """The start image and the boot loaders, written after the comparison, are read back too."""

    def lost_on_the_storage(self, name: str) -> list[str]:
        """Install with a storage that changes the file `name` below the test root on sync."""
        changed = self.root / name
        self.executable(
            "bin/sync",
            f'#!/bin/sh\n{self.log}[ -e "{changed}" ] && echo x >> "{changed}"\nexit 0\n',
        )
        return self.install()

    def assert_failed(self, calls: list[str], what: str) -> None:
        self.check(
            f"{what}: the failure is shown instead of switching off",
            self.shown()[-1:] == ["install-failed.png"] and "systemctl poweroff" not in calls,
            (self.shown(), calls),
        )

    def test_a_start_image_the_storage_did_not_keep(self) -> None:
        calls = self.lost_on_the_storage("run/target/boot/initrd.img-6.12.0-test")
        self.assert_failed(calls, "start image")
        later = [call for call in calls if call.split()[0] == "efibootmgr"]
        self.check("... and no boot loader is placed", later == [], later)

    def test_a_boot_loader_the_storage_did_not_keep(self) -> None:
        calls = self.lost_on_the_storage("run/target-esp/EFI/BOOT/BOOTX64.EFI")
        self.assert_failed(calls, "boot loader")
        entries = [call for call in calls if call.startswith("efibootmgr -c ")]
        self.check("... and no entry of the firmware points to it", entries == [], entries)


class PartitionsTest(InstallerCase):
    """Formatting starts only when both partitions are there."""

    def test_a_missing_first_partition_stops_it(self) -> None:
        sfdisk = (
            f'#!/bin/sh\n{self.log}cat > /dev/null\nfor last; do :; done\ntouch "${{last}}p2"\n'
        )
        self.executable("bin/sfdisk", sfdisk)
        calls = self.install()
        made = [call for call in calls if call.startswith("mkfs.")]
        self.check("nothing is formatted", made == [], made)
        self.check("the failure is shown", self.shown()[-1:] == ["install-failed.png"], calls)


class StickClosedTest(InstallerCase):
    """The stick is written for the log and closed again, whatever the end."""

    def remounts(self, calls: list[str]) -> list[str]:
        return [call for call in calls if call.startswith("mount -o remount,")]

    def test_closed_after_success(self) -> None:
        remounts = self.remounts(self.install())
        self.check(
            "the last word on the stick is read-only",
            remounts[-1:] == [f"mount -o remount,ro,{CARD_OPTIONS}"],
            remounts,
        )

    def test_closed_after_a_failure(self) -> None:
        self.drive("mmcblk0", "SD")  # no internal storage: refused before anything is touched
        remounts = self.remounts(self.install())
        self.check(
            "the log is written, then the stick closed: the tablet is simply switched off",
            remounts
            == [f"mount -o remount,rw,{CARD_OPTIONS}", f"mount -o remount,ro,{CARD_OPTIONS}"],
            remounts,
        )


class DisarmTest(InstallerCase):
    """The trigger leaves the stick before the screen says "done": the stick is pulled then."""

    def test_disarmed_before_done_and_before_the_report(self) -> None:
        trigger = self.root / "card/aludra-install.txt"
        noted = f'{self.log}[ -e "{trigger}" ] && echo "armed $(basename "$0")" >> {self.calls}\n'
        self.executable("bin/aludra-diagnosis", "#!/bin/sh\n" + noted + "exit 0\n")
        self.executable("bin/mpv", "#!/bin/sh\n" + noted + "exit 0\n")
        calls = self.install()
        done = next(i for i, call in enumerate(calls) if call.endswith("/install-done.png"))
        report = calls.index("aludra-diagnosis now")
        opened = calls.index(f"mount -o remount,rw,{CARD_OPTIONS}")
        self.check('the stick is opened before "done" and before the report', opened < done, calls)
        self.check("... and what was removed is written out", "sync " in calls[opened:done], calls)
        self.check("... the report comes after both", opened < report, calls)
        armed = [call for call in calls if call in ("armed mpv", "armed aludra-diagnosis")]
        # The pictures before the end see the trigger, "done" and the report must not.
        late = [call for call in calls[min(done, report) :] if call.startswith("armed ")]
        self.check("neither of them still sees the trigger", late == [], (armed, calls))

    def test_a_stick_that_stays_armed_is_not_done(self) -> None:
        refusing = "#!/bin/sh\n" + self.log + 'case "$2" in remount,rw,*) exit 32 ;; esac\n'
        self.executable("bin/mount", refusing)
        calls = self.install()
        self.check(
            'the screen says that the stick installs again, never "done"',
            self.shown()[-1:] == ["install-armed.png"] and "install-done.png" not in self.shown(),
            self.shown(),
        )
        self.check("... and stays: no switching off", "systemctl poweroff" not in calls, calls)
        closed = [call for call in calls if call.startswith("mount -o remount,")][-1:]
        self.check(
            "... the stick is closed again", closed == [f"mount -o remount,ro,{CARD_OPTIONS}"]
        )
        self.check(
            "the installation itself went through",
            any(c.startswith("efibootmgr -c") for c in calls),
        )

    def test_a_trigger_that_cannot_be_deleted_is_not_done(self) -> None:
        trigger = self.root / "card/aludra-install.txt"
        self.executable(
            "bin/rm", f'#!/bin/sh\ncase "$*" in *"{trigger}"*) exit 1 ;; esac\nexec /bin/rm "$@"\n'
        )
        self.install()
        self.check("the stick is not called done", self.shown()[-1:] == ["install-armed.png"])
        log = (self.root / "card/aludra-install-log.txt").read_text()
        self.check(
            "the log on the stick says why", "trigger could not be removed" in log, log[-300:]
        )


class StartMediumTest(InstallerCase):
    """A start medium that cannot be named is no proof that the target is another drive."""

    def test_start_medium_that_cannot_be_named(self) -> None:
        (self.root / "start-disk").write_text("")
        self.assert_untouched("lsblk names no start medium")

    def test_start_medium_that_does_not_exist(self) -> None:
        (self.root / "start-disk").write_text("sdz\n")
        self.assert_untouched("the start medium is no drive")


class ServiceStoppedTest(InstallerCase):
    """The service of the frame does not run while the installation counts down and copies."""

    def test_the_service_is_stopped_before_the_countdown(self) -> None:
        calls = self.install()
        stop = "systemctl stop aludra.service"
        self.check("the service of the frame is stopped", stop in calls, calls)
        # The countdown is the first wait of 30 s (its picture is started in the background).
        countdown = "sleep 30"
        self.check(
            "... before the countdown (a press of the power button does nothing then)",
            stop in calls and countdown in calls and calls.index(stop) < calls.index(countdown),
            calls,
        )

    def test_a_service_that_does_not_stop_is_a_failure(self) -> None:
        self.executable(
            "bin/systemctl",
            "#!/bin/sh\n" + self.log + '[ "$1 $2" != "stop aludra.service" ]\n',
        )
        self.assert_untouched("the service cannot be stopped")
