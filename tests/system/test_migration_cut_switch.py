"""commit and rollback cut off before each of their changes (migration_cuts.py says how)."""

from __future__ import annotations

from migration.aludra_migrate import layout
from tests.system.migration_case import booted
from tests.system.migration_cuts import InterruptedCase


class SwitchTest(InterruptedCase):
    """commit and rollback: one state or the other starts, and a second run completes."""

    def setUp(self) -> None:
        super().setUp()
        self.old_device("A")
        self.check("prepare", self.migrate("prepare") == 0, self.output)

    def test_commit(self) -> None:
        self.keep("fotorahmen-web.service\nfotorahmen-display.service\n")
        total = self.changes_of("commit")
        for number in range(1, total + 1):
            where = self.stopped("commit", number)
            state = booted(self)
            self.check(f"cut before {where!r}: one state starts", state in ("old", "new"), state)
            again = self.migrate("commit")
            self.check(f"cut before {where!r}: commit completes", again == 0, self.output)
            self.check(f"cut before {where!r}: the new state starts", booted(self) == "new")
            self.check(
                f"cut before {where!r}: old data untouched", self.old_data() == self.restored
            )

    def test_rollback_after_an_interrupted_commit(self) -> None:
        self.keep("fotorahmen-web.service\nfotorahmen-display.service\n")
        total = self.changes_of("commit")
        for number in range(1, total + 1):
            where = self.stopped("commit", number)
            back = self.migrate("rollback")
            self.check(f"cut before {where!r}: rollback completes", back == 0, self.output)
            self.check(f"cut before {where!r}: the old state starts", booted(self) == "old")

    def test_resume_cut_off_as_its_time_limit_would(self) -> None:
        """The unit that finishes a switch at boot is stopped after a while (TimeoutStartSec)."""
        self.keep("fotorahmen-web.service\nfotorahmen-display.service\n")
        intent = self.root / layout.INTENT.lstrip("/")
        number = 1
        while not intent.exists():  # a commit cut right after the switch was decided
            self.stopped("commit", number)
            number += 1
        self.keep("")
        total = self.changes_of("resume")
        self.check("resume has steps to be cut at", total > 1, total)
        for cut in range(1, total + 1):
            where = self.stopped("resume", cut)
            done = not intent.exists()  # the intent goes last but for the tidying up
            self.check(f"cut before {where!r}: decided or done", not done or booted(self) == "new")
            again = self.migrate("resume")
            self.check(f"cut before {where!r}: the next start finishes", again == 0, self.output)
            self.check(f"cut before {where!r}: the new state starts", booted(self) == "new")
            self.check(f"cut before {where!r}: nothing left to finish", not intent.exists())

    def test_resume_that_fails(self) -> None:
        """A failure at boot leaves the intent. The start after it finishes the switch."""
        self.keep("fotorahmen-web.service\nfotorahmen-display.service\n")
        intent = self.root / layout.INTENT.lstrip("/")
        number = 1
        while not intent.exists():
            self.stopped("commit", number)
            number += 1
        self.keep("")
        total = self.changes_of("resume")
        for failing in range(1, total + 1):
            self.restore()
            status = self.migrate("resume", fail_at=failing)
            where = self.changes[-1]
            self.check(f"fails at {where!r}: status", status == 1, self.output)
            self.check(f"fails at {where!r}: says so", "resume: invented" in self.output)
            self.check(f"fails at {where!r}: no restart", "reboot" not in " ".join(self.calls()))
            self.check(f"fails at {where!r}: the next start finishes", booted(self) == "new")
            self.check(f"fails at {where!r}: nothing left to finish", not intent.exists())

    def test_commit_that_fails(self) -> None:
        self.keep("fotorahmen-web.service\nfotorahmen-display.service\n")
        total = self.changes_of("commit")
        for number in range(1, total + 1):
            self.restore()
            status = self.migrate("commit", fail_at=number)
            where = self.changes[-1]
            # Before the switch is complete a failure. After it a note on the running system.
            told = (status == 1 and "commit: invented" in self.output) or "note:" in self.output
            self.check(f"fails at {where!r}: says so", told, self.output)
            self.check(f"fails at {where!r}: one state starts", self.state_after_failure())
            self.check(
                f"fails at {where!r}: commit again", self.migrate("commit") == 0, self.output
            )
            self.check(f"fails at {where!r}: the new state starts", booted(self) == "new")
