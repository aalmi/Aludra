"""commit, rollback and commit again: what the new state stored comes back (docs/updates.md).

The copy of the data is made of hard links, and the mode of a file belongs to the file: when
the new service closed `settings.json` in place, it changed the file of the old state too,
the fingerprint of the old data no longer held, and the second commit copied the old data
again over everything the new state had stored.
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

from migration.aludra_migrate import data, layout
from migration.aludra_migrate.host import Host
from service.frame_service import files
from service.frame_service.settings import SettingsStore
from service.frame_service.write_window import WriteWindow
from service.tests.system_samples import DEFAULTS
from tests.system.test_migration_steps import StateACase

NEW_PHOTO = "srv/aludra/photos/20261128-100000-000-neu.jpg"
OLD_SETTINGS, NEW_SETTINGS = "etc/fotorahmen/settings.json", "etc/aludra/settings.json"


class ForwardAgainTest(StateACase):
    """The old state did not run in between: the second commit keeps the data of the new one."""

    def setUp(self) -> None:
        super().setUp()
        (self.root / OLD_SETTINGS).chmod(0o644)  # as older images left it
        self.before = self.old_data()

    def back_and_forward(self) -> None:
        files.write_atomic(self.root / NEW_PHOTO, b"jpeg")
        self.run_steps("rollback")
        self.migrate("check")
        self.check("check: the data would be kept", "keep the data" in self.output, self.output)
        self.run_steps("commit")
        self.check("nothing is copied again", "copying them again" not in self.output, self.output)
        self.check("the photo of the new state is still there", (self.root / NEW_PHOTO).is_file())

    def test_prepare_after_a_rollback_keeps_what_the_new_state_stored(self) -> None:
        self.run_steps("prepare", "commit")
        files.write_atomic(self.root / NEW_PHOTO, b"jpeg")
        self.run_steps("rollback", "prepare")
        self.check("prepare says that it kept the data", "data kept" in self.output, self.output)
        self.check("the photo of the new state is still there", (self.root / NEW_PHOTO).is_file())
        self.run_steps("commit")
        self.check("... also after the commit", (self.root / NEW_PHOTO).is_file())

    def test_prepare_copies_again_what_the_old_state_changed(self) -> None:
        self.run_steps("prepare", "commit", "rollback")
        files.write_atomic(self.root / "srv/fotorahmen/photos/alt.jpg", b"jpeg")
        self.migrate("check")
        self.check("check names the loss", "is replaced by that copy" in self.output, self.output)
        self.run_steps("prepare")
        self.check("copied", "data copied" in self.output, self.output)
        self.check("the new photo came along", (self.root / "srv/aludra/photos/alt.jpg").is_file())

    def same_file(self) -> bool:
        return (self.root / OLD_SETTINGS).samefile(self.root / NEW_SETTINGS)

    def test_the_service_closes_its_settings_without_touching_the_old_state(self) -> None:
        self.run_steps("prepare", "commit")
        self.check("the settings are one file under two names", self.same_file())
        store = SettingsStore(self.root / NEW_SETTINGS, WriteWindow(active=False), DEFAULTS)
        with contextlib.redirect_stdout(io.StringIO()):
            store.close_mode()  # what the service does at every start
        new_mode = (self.root / NEW_SETTINGS).stat().st_mode & 0o777
        self.check("the settings of the new state are closed", new_mode == 0o600, oct(new_mode))
        self.check("the old data are exactly as before", self.old_data() == self.before)
        self.back_and_forward()

    def test_a_mode_changed_through_the_copy_is_no_change_of_the_old_data(self) -> None:
        self.run_steps("prepare", "commit")
        (self.root / NEW_SETTINGS).chmod(0o600)  # in place: the old file with it
        self.back_and_forward()

    def test_a_record_of_the_first_format_holds_after_the_service_closed_in_place(self) -> None:
        """A device that was prepared and switched before this was fixed."""
        self.run_steps("prepare")
        host = Host(self.root)
        first_format = data._digest(host, data._entry)
        record = self.root / layout.RECORD.lstrip("/")
        content = json.loads(record.read_text(encoding="utf-8"))
        record.write_text(json.dumps({**content, "fingerprint": first_format}), encoding="utf-8")
        self.check("as prepared", data.unchanged(host, first_format))
        self.run_steps("commit")
        (self.root / NEW_SETTINGS).chmod(0o600)
        self.check("closed in place", data.unchanged(host, first_format))
        self.back_and_forward()
        (self.root / OLD_SETTINGS).chmod(0o640)
        self.check("any other mode is a change", not data.unchanged(host, first_format))


class FingerprintTest(StateACase):
    """What counts as a change of the old data, and what does not."""

    def changed_by(self, name: str, change: str) -> bool:
        host = Host(self.root)
        before = data.fingerprint(host)
        path: Path = self.root / name
        if change == "mode":
            path.chmod(0o700 if path.stat().st_mode & 0o777 != 0o700 else 0o750)
        else:
            files.write_atomic(path, path.read_bytes())
        return not data.unchanged(host, before)

    def test_content_counts_and_the_mode_of_a_file_does_not(self) -> None:
        self.check("mode of a file", not self.changed_by(OLD_SETTINGS, "mode"))
        self.check("mode of a folder", self.changed_by("srv/fotorahmen/photos", "mode"))
        self.check("a file written anew", self.changed_by(OLD_SETTINGS, "written"))
