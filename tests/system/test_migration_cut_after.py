"""rollback and cleanup of a switched device, cut off before each change (migration_cuts.py)."""

from __future__ import annotations

from migration.aludra_migrate import layout
from tests.system.migration_case import booted
from tests.system.migration_cuts import OLD_DATA, InterruptedCase


class AfterCommitTest(InterruptedCase):
    """rollback and cleanup of a device that has switched."""

    def setUp(self) -> None:
        super().setUp()
        self.old_device("A")
        for step in ("prepare", "commit"):
            self.check(step, self.migrate(step) == 0, self.output)
        self.keep("aludra.service\naludra-display.service\n")

    def test_rollback(self) -> None:
        total = self.changes_of("rollback")
        for number in range(1, total + 1):
            where = self.stopped("rollback", number)
            state = booted(self)
            self.check(f"cut before {where!r}: one state starts", state in ("old", "new"), state)
            back = self.migrate("rollback")
            self.check(f"cut before {where!r}: rollback completes", back == 0, self.output)
            self.check(f"cut before {where!r}: the old state starts", booted(self) == "old")
            self.check(
                f"cut before {where!r}: old data as before", self.old_data() == self.restored
            )

    def test_cleanup(self) -> None:
        total = self.changes_of("cleanup")
        for number in range(1, total + 1):
            where = self.stopped("cleanup", number)
            self.check(f"cut before {where!r}: the new state starts", booted(self) == "new")
            if (self.root / "etc/aludra-migration/cleanup-started").exists():
                self.check(f"cut before {where!r}: no way back", self.migrate("rollback") == 1)
            unfinished = self.migrate("status") == 0 and "state: fresh" not in self.output
            tool = self.exists(layout.INSTALLED_TOOL)
            self.check(f"cut before {where!r}: the tool is there to finish", tool or not unfinished)
            done = self.migrate("cleanup")
            self.check(f"cut before {where!r}: cleanup completes", done == 0, self.output)
            self.check(f"cut before {where!r}: still the new state", booted(self) == "new")
            gone = not any((self.root / old).exists() for old in OLD_DATA)
            self.check(f"cut before {where!r}: the old data are gone", gone)
            left = [path for path in (layout.STATE, layout.INSTALLED_TOOL) if self.exists(path)]
            self.check(f"cut before {where!r}: nothing of the migration is left", left == [], left)

    def exists(self, device_path: str) -> bool:
        return (self.root / device_path.lstrip("/")).exists()
