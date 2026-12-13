"""prepare cut off before each of its changes (migration_cuts.py says how)."""

from __future__ import annotations

from tests.system.migration_case import booted
from tests.system.migration_cuts import InterruptedCase


class PrepareTest(InterruptedCase):
    """prepare never decides anything: the old state starts after any interruption."""

    def check_prepare(self, kind: str) -> None:
        self.old_device(kind)
        self.keep("fotorahmen-web.service\nfotorahmen-display.service\n")
        total = self.changes_of("prepare")
        self.check("prepare makes changes", total > 10, total)
        for number in range(1, total + 1):
            where = self.stopped("prepare", number)
            self.check(f"cut before {where!r}: the old state starts", booted(self) == "old")
            again = self.migrate("prepare")
            self.check(f"cut before {where!r}: prepare completes", again == 0, self.output)
            self.check(
                f"cut before {where!r}: old data untouched", self.old_data() == self.restored
            )
            self.check(f"cut before {where!r}: still the old state", booted(self) == "old")
            self.check(f"cut before {where!r}: commit", self.migrate("commit") == 0, self.output)
            self.check(f"cut before {where!r}: then the new state", booted(self) == "new")

    def test_state_a(self) -> None:
        self.check_prepare("A")

    def test_state_v1(self) -> None:
        self.check_prepare("V1")
