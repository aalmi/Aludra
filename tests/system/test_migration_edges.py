"""The migration where it meets what it did not make itself.

Changes of the old state after prepare, links it did not write, a stop that fails halfway and a
switch cut off before its last step.
"""

from __future__ import annotations

import os
import posixpath
from unittest import mock

from migration.aludra_migrate import layout
from tests.system import migration_device
from tests.system.migration_case import booted
from tests.system.test_migration_steps import StateACase


class EdgesTest(StateACase):
    """What the old state did on its own is followed, and nothing is left half done."""

    def test_a_resume_unit_left_enabled_goes_with_its_file(self) -> None:
        self.run_steps("prepare", "commit")
        # A switch cut off after the intent was removed, before the resume unit was disabled.
        wants = self.root / migration_device.UNITS / f"{layout.RESUME_WANTED_BY}.wants"
        wants.mkdir(parents=True, exist_ok=True)
        link = wants / layout.RESUME_UNIT
        if not link.is_symlink():
            link.symlink_to(f"/etc/systemd/system/{layout.RESUME_UNIT}")
        self.active.write_text("aludra.service\n")
        self.run_steps("cleanup")
        self.check("no link to the resume unit is left", not link.is_symlink())

    def test_a_file_the_old_state_changed_after_prepare_comes_back(self) -> None:
        self.run_steps("prepare")
        hosts = self.root / "etc/hosts"
        hosts.write_text(hosts.read_text() + "192.0.2.7 drucker\n")  # changed while it ran on
        self.run_steps("commit")
        self.check("the new state has it", "192.0.2.7 drucker" in hosts.read_text(), hosts)
        self.run_steps("rollback")
        self.check("the way back keeps it", "192.0.2.7 drucker" in hosts.read_text(), hosts)

    def test_relative_links_of_the_old_state_come_back(self) -> None:
        links = list((self.root / migration_device.WANTS).glob("fotorahmen*"))
        self.check("the old state has links", links != [])
        for link in links:
            target = str(link.readlink())
            link.unlink()
            link.symlink_to(posixpath.relpath(target, f"/{migration_device.WANTS}"))
        self.run_steps("prepare", "commit", "rollback")
        self.check("the old state starts", booted(self) == "old")
        relative = [link for link in links if not str(link.readlink()).startswith("/")]
        self.check("... with its links as they were", relative == links, relative)

    def test_a_stop_that_fails_halfway_starts_the_old_state_again(self) -> None:
        running = sorted(self.active.read_text().split())
        with mock.patch.dict(os.environ, {"FAKE_STOP_FAILS": "1"}):
            status = self.migrate("prepare")
        self.check("prepare stops", status != 0 and "failed" in self.output, self.output)
        again = sorted(self.active.read_text().split())
        self.check("the units that ran run again", again == running, again)
