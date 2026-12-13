"""The migrated device is installed already: no installer, and the display starts with any card.

Like the copy aludra-install makes (test_installed_copy.py): the installer stays disabled and
a drop-in resets the conditions of the display. Both come with commit and go with rollback.
"""

from __future__ import annotations

from migration.aludra_migrate import layout
from tests.system.migration_case import booted
from tests.system.test_migration_steps import StateACase

UNITS = "etc/systemd/system"
INSTALLER = "aludra-install.service"
DROP_IN = layout.INSTALLED_DROP_IN.lstrip("/")


class InstalledTest(StateACase):
    """commit leaves the installer off and lets the display start. rollback undoes it."""

    def links(self, unit: str) -> list[str]:
        """Return the links that enable `unit` (dangling here: they point into the device)."""
        folders = (self.root / UNITS).glob("*.wants")
        return sorted(str(folder / unit) for folder in folders if (folder / unit).is_symlink())

    def installer_links(self) -> list[str]:
        return self.links(INSTALLER)

    def test_the_old_state_had_its_installer_enabled(self) -> None:
        old = self.links("fotorahmen.service")
        self.check("the imitated device has the old installer enabled", old != [], old)

    def test_commit_disables_the_install_trigger(self) -> None:
        self.run_steps("prepare")
        self.check("prepare does not place the drop-in", not (self.root / DROP_IN).exists())
        self.run_steps("commit")
        self.check("the new state starts", booted(self) == "new")
        self.check("the installer is not enabled", self.installer_links() == [])
        lines = (self.root / DROP_IN).read_text().splitlines()
        self.check(
            "the display starts with a trigger on the card as well",
            lines[1:] == ["[Unit]", "ConditionPathExists="],
            lines,
        )
        self.check("readable for systemd", (self.root / DROP_IN).stat().st_mode & 0o777 == 0o644)

    def test_rollback_takes_the_drop_in_back(self) -> None:
        self.run_steps("prepare", "commit", "rollback")
        self.check("the old state starts", booted(self) == "old")
        self.check("the drop-in is gone", not (self.root / DROP_IN).exists())
        old = self.links("fotorahmen.service")
        self.check("the old installer is enabled as before", old != [], old)
        self.run_steps("commit")
        self.check(
            "and forward again: no installer, the drop-in",
            self.installer_links() == [] and (self.root / DROP_IN).is_file(),
        )

    def test_check_says_so(self) -> None:
        self.run_steps("prepare", "check")
        self.check("check names it", "not the installer" in self.output, self.output)
