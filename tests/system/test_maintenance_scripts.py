"""aludra-diagnosis and aludra-write-protection: they write completely, or say that they failed.

The diagnosis writes its report onto the photo card, which comes from outside: a link or a
folder there under the name of the report must not lead the script of root anywhere else. The
write protection must not report a switch it could not write.
"""

from __future__ import annotations

from tests.lib.paths import SCRIPTS
from tests.system.shell_case import ShellCase

REPORT = "aludra-diagnosis-report.txt"
# Programs the report asks that are not there in every test environment, or that would read the
# machine running the test: each answers with one line.
QUIET = ("journalctl", "dmesg", "iw", "wpa_cli", "lsblk", "lsmod", "uname")
TABLE = "LABEL=FRINTERN  /  ext4  noatime,errors=remount-ro  0 1\n"
# Lines somebody added to the table by hand: the switch keeps them.
OWN_LINES = ["# added by hand", "LABEL=FOTOS  /media/fotos  vfat  ro,nofail  0 0"]
# The places the switch itself writes a line for, switched on and off (mount points, not files).
SWITCHED = {"on": ["/", "/tmp", "/var"], "off": ["/", "/tmp"]}  # noqa: S108


class DiagnosisTest(ShellCase):
    """The report reaches the card in one rename, the card is closed again afterwards."""

    def setUp(self) -> None:
        super().setUp()
        for name in QUIET:
            self.executable(f"bin/{name}", f"#!/bin/sh\necho {name}\n")
        self.executable("bin/mountpoint", "#!/bin/sh\nexit 0\n")
        self.script = self.device_script("aludra-diagnosis")
        self.elsewhere = self.root / "elsewhere"
        self.elsewhere.write_text("a file of the frame\n")

    def remounts(self) -> list[str]:
        return [call for call in self.recorded() if call.startswith("mount -o remount")]

    def test_a_link_with_the_name_of_the_report_is_replaced(self) -> None:
        (self.root / "card" / REPORT).symlink_to(self.elsewhere)
        result = self.run_script(self.script, "now")
        self.check("the report is written", result.returncode == 0, result.stdout)
        written = self.root / "card" / REPORT
        self.check(
            "... as a file of its own, the link's target untouched",
            not written.is_symlink()
            and "=== Aludra diagnosis" in written.read_text()
            and self.elsewhere.read_text() == "a file of the frame\n",
        )
        left = sorted(path.name for path in (self.root / "card").iterdir())
        self.check("nothing half-written stays", left == [REPORT], left)
        options = "nosuid,nodev,noexec,nosymfollow /media/card"
        self.check(
            "the card is opened and closed again with the options it was mounted with",
            self.remounts() == [f"mount -o remount,rw,{options}", f"mount -o remount,ro,{options}"],
            self.remounts(),
        )

    def test_a_folder_with_the_name_of_the_report_stops_it(self) -> None:
        folder = self.root / "card" / REPORT
        folder.mkdir()
        result = self.run_script(self.script, "now")
        self.check("the script says it failed", result.returncode != 0, result.stdout)
        self.check("nothing is written into the folder", list(folder.iterdir()) == [])
        self.check(
            "the card is closed again all the same",
            self.remounts()[-1:]
            == ["mount -o remount,ro,nosuid,nodev,noexec,nosymfollow /media/card"],
            self.remounts(),
        )


class DiagnosisStartTest(ShellCase):
    """Started at boot: only a trigger file on the card starts it, and only after the wait."""

    def setUp(self) -> None:
        super().setUp()
        for name in QUIET:
            self.executable(f"bin/{name}", f"#!/bin/sh\necho {name}\n")
        self.executable("bin/mountpoint", "#!/bin/sh\nexit 0\n")
        self.executable("bin/sleep", "#!/bin/sh\n" + self.log)
        self.script = self.device_script("aludra-diagnosis")

    def started(self, trigger: str) -> tuple[int, list[str], bool]:
        """Run the start path with a trigger file of that name (none if empty)."""
        if trigger:
            (self.root / "card" / trigger).write_text("")
        result = self.run_script(self.script)
        waits = [call for call in self.recorded() if call.startswith("sleep")]
        return result.returncode, waits, (self.root / "card" / REPORT).exists()

    def test_without_a_trigger_file_nothing_happens(self) -> None:
        status, waits, written = self.started("")
        self.check("it ends at once without a report", (status, waits, written) == (0, [], False))
        self.check("the card is not opened", self.recorded() == [], self.recorded())

    def test_the_trigger_file_starts_the_report_after_the_wait(self) -> None:
        status, waits, written = self.started("aludra-diagnosis.txt")
        self.check("waits once, then writes", (status, waits, written) == (0, ["sleep 60"], True))

    def test_the_name_of_the_first_version_starts_it_as_well(self) -> None:
        status, waits, written = self.started("DIAGNOSE.txt")
        self.check("waits once, then writes", (status, waits, written) == (0, ["sleep 60"], True))


class WriteProtectionTest(ShellCase):
    """Switching the write protection of a system mounted elsewhere (as the installer does)."""

    def setUp(self) -> None:
        super().setUp()
        self.script = self.redirect(SCRIPTS / "aludra-write-protection", "bin/protection")
        self.target = self.root / "target"
        (self.target / "etc").mkdir(parents=True)
        (self.target / "etc/fstab").write_text(TABLE)

    def test_switched_on(self) -> None:
        self.executable("bin/sync", "#!/bin/sh\n" + self.log)
        result = self.run_script(self.script, "on", str(self.target))
        self.check(
            "reported", result.returncode == 0 and "Write protection: on" in result.stdout, result
        )
        table = self.target / "etc/fstab"
        self.check(
            "the new table is on the disk before the rename, the rename after it",
            self.recorded()[:2] == [f"sync {table}.new", f"sync {table.parent}"],
            self.recorded(),
        )
        root = (self.target / "etc/fstab").read_text().splitlines()[0]
        self.check("the root is mounted read-only", " ro,noatime" in root, root)

    def test_a_table_that_cannot_be_written_is_no_success(self) -> None:
        (self.target / "etc/fstab.new").mkdir()  # in the way of the new table
        result = self.run_script(self.script, "on", str(self.target))
        self.check(
            "the script fails and does not claim the switch",
            result.returncode != 0 and "Write protection: on" not in result.stdout,
            result.stdout,
        )
        self.check("the table is as it was", (self.target / "etc/fstab").read_text() == TABLE)

    def test_other_lines_of_the_table_stay(self) -> None:
        (self.target / "etc/fstab").write_text(TABLE + "\n".join(OWN_LINES) + "\n")
        for switch, places in SWITCHED.items():
            result = self.run_script(self.script, switch, str(self.target))
            lines = (self.target / "etc/fstab").read_text().splitlines()
            mounted = [line.split()[1] for line in lines if not line.startswith("#")]
            self.check(
                f"{switch}: the lines added by hand stay, the system's lines once each",
                result.returncode == 0
                and all(line in lines for line in OWN_LINES)
                and sorted(mounted) == sorted([*places, "/media/fotos"]),
                lines,
            )


class RunningSystemTest(ShellCase):
    """Switched on the running system: the root is closed again if it was read-only."""

    def setUp(self) -> None:
        super().setUp()
        places = {"$TARGET/etc/fstab": "etc/fstab", "$TARGET/srv": "srv"}
        self.script = self.device_script("aludra-write-protection", **places)
        (self.root / "etc/fstab").write_text(TABLE)

    def switch(self, mounted: str) -> list[str]:
        (self.root / "mount-options").write_text(mounted + "\n")
        self.calls.write_text("")
        result = self.run_script(self.script, "on")
        self.check("switched", result.returncode == 0 and "Write protection: on" in result.stdout)
        return self.recorded()

    def test_a_read_only_root_is_closed_again(self) -> None:
        self.check(
            "opened for the table, closed again afterwards",
            self.switch("ro,noatime") == ["mount -o remount,rw /", "mount -o remount,ro /"],
            self.recorded(),
        )
        self.check("a writable root is left as it is", self.switch("rw,noatime") == [])
        (self.root / "etc/fstab.new").mkdir()
        (self.root / "mount-options").write_text("ro,noatime\n")
        self.calls.write_text("")
        result = self.run_script(self.script, "off")
        self.check(
            "also when the table cannot be written",
            result.returncode != 0 and self.recorded()[-1:] == ["mount -o remount,ro /"],
            (result.stdout, self.recorded()),
        )

    def test_a_root_the_service_closed_meanwhile_is_opened_again(self) -> None:
        # The table cannot be written at first (the service closed the root after it was
        # opened). Opening it again lets the second attempt through.
        (self.root / "etc/fstab.new").mkdir()
        counter = self.root / "opened"
        self.executable(
            "bin/mount",
            "#!/bin/sh\n"
            + self.log
            + f'case "$*" in *remount,rw*) echo x >> {counter}\n'
            + f'  [ "$(wc -l < {counter})" -lt 2 ] || rmdir {self.root}/etc/fstab.new ;; esac\n',
        )
        (self.root / "mount-options").write_text("ro,noatime\n")
        result = self.run_script(self.script, "on")
        self.check(
            "switched after opening the root again",
            result.returncode == 0 and "Write protection: on" in result.stdout,
            result.stdout,
        )
        self.check(
            "... and closed once at the end",
            self.recorded()
            == ["mount -o remount,rw /", "mount -o remount,rw /", "mount -o remount,ro /"],
            self.recorded(),
        )
