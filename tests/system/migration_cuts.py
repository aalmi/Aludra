"""Cutting the migration off before each of its changes, as a power cut or a kill would.

For every n: a fresh copy of the device, the step stopped before its n-th change, then the
device started in thought (`booted`): it has to come up completely old or completely new.
Run again, the step has to complete. The tests are in test_migration_cut_*.py.
"""

from __future__ import annotations

import shutil

from service.tests import legacy_samples
from tests.lib.temp import temp_dir
from tests.system import migration_device
from tests.system.migration_case import MigrationCase, Stop, booted

OLD_DATA = ("etc/fotorahmen", "srv/fotorahmen")


class InterruptedCase(MigrationCase):
    """A device kept in a starting position that every attempt begins from."""

    def keep(self, active: str) -> None:
        """Remember the device as it is now, with the units that run."""
        self.kept = temp_dir(self) / "kept"
        migration_device.clone(self.root, self.kept)
        self.kept_active = active

    def restore(self) -> None:
        """Put the device back into the remembered position."""
        shutil.rmtree(self.root)
        migration_device.clone(self.kept, self.root)
        self.active.write_text(self.kept_active)
        self.calls()
        self.restored = self.old_data()

    def changes_of(self, step: str) -> int:
        """Return how many changes the step makes from the starting position."""
        self.restore()
        self.check(f"{step} without interruption", self.migrate(step) == 0, self.output)
        return len(self.changes)

    def stopped(self, step: str, number: int) -> str:
        """Start from the kept position, run the step until its n-th change. Return the change."""
        self.restore()
        try:
            self.migrate(step, stop_at=number)
        except Stop as stop:
            return str(stop)
        raise AssertionError(f"{step} made fewer than {number} changes")

    def state_after_failure(self) -> bool:
        """Tell whether the device is consistent after a failed commit. Restart it in thought.

        Before the intent the old state has to run again. After it the switch is decided.
        """
        decided = (self.root / "etc/aludra-migration/intent").exists()
        state = booted(self)
        running = self.active.read_text().split()
        return state == "new" or (not decided and "fotorahmen-web.service" in running)

    def old_data(self) -> dict[str, object]:
        """Return everything that says who the files of the old data are."""
        return {old: legacy_samples.identity(self.root / old) for old in OLD_DATA}
