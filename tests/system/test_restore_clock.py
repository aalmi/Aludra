"""aludra-restore-clock: the clock stamp of the data area becomes the one of timesyncd."""

from __future__ import annotations

import configparser
import os

from tests.lib.paths import ROOTFS
from tests.system.shell_case import ShellCase

TIMESYNC = "var/lib/systemd/timesync"
DROP_IN = ROOTFS / "etc/systemd/system/systemd-timesyncd.service.d/aludra.conf"
STAMP_AT = 1_790_000_000  # a time in 2026
CLOCK_AT = 1_700_000_000  # the time an older run of timesyncd left


class RestoreTest(ShellCase):
    """Only a stamp newer than timesyncd's own file counts. Without one nothing happens."""

    def setUp(self) -> None:
        super().setUp()
        self.executable("bin/chown", "#!/bin/sh\n" + self.log)
        self.executable("bin/date", "#!/bin/sh\necho 2026-09-21\n")
        places = {"/var/lib/systemd/timesync": TIMESYNC}
        self.script = self.device_script("aludra-restore-clock", **places)
        self.stamp = self.root / "srv/aludra/clock"
        self.clock = self.root / TIMESYNC / "clock"

    def test_the_stamp_is_handed_on(self) -> None:
        self.stamp.write_bytes(b"")
        os.utime(self.stamp, (STAMP_AT, STAMP_AT))
        result = self.run_script(self.script)
        self.check("the script succeeds", result.returncode == 0, result)
        self.check("timesyncd's file has the time", self.clock.stat().st_mtime == STAMP_AT)
        owner = [line for line in self.recorded() if line.startswith("chown ")]
        self.check("... and the owner of its folder", len(owner) == 1, self.recorded())

    def test_an_older_stamp_changes_nothing(self) -> None:
        self.stamp.write_bytes(b"")
        os.utime(self.stamp, (CLOCK_AT, CLOCK_AT))
        self.clock.parent.mkdir(parents=True)
        self.clock.write_bytes(b"")
        os.utime(self.clock, (STAMP_AT, STAMP_AT))
        result = self.run_script(self.script)
        self.check("the script succeeds", result.returncode == 0, result)
        self.check("the newer time stays", self.clock.stat().st_mtime == STAMP_AT)

    def test_without_a_stamp_nothing_is_made(self) -> None:
        result = self.run_script(self.script)
        self.check("the script succeeds", result.returncode == 0 and result.stdout == "", result)
        self.check("no file of timesyncd is made", not self.clock.exists())

    def test_the_drop_in_runs_it_before_timesyncd_without_holding_it_up(self) -> None:
        parser = configparser.RawConfigParser(strict=False)
        parser.optionxform = str  # type: ignore[assignment,method-assign]  # keys keep their case
        parser.read(DROP_IN, encoding="utf-8")
        self.check(
            "with full rights, a failure does not stop timesyncd",
            parser["Service"]["ExecStartPre"] == "-+/usr/local/bin/aludra-restore-clock",
        )
        self.check(
            "after the data area is mounted",
            parser["Unit"]["RequiresMountsFor"] == "/srv/aludra",
        )
