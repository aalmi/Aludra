"""The migration of a device, step by step: check, prepare, commit, rollback, cleanup."""

from __future__ import annotations

import fcntl
import json
import shutil

from service.frame_service import files
from service.tests import legacy_samples
from tests.system import migration_device
from tests.system.migration_case import MigrationCase, booted, bundle_folder

OLD_DATA = ("etc/fotorahmen", "srv/fotorahmen")
STEPS = ("check", "status", "prepare", "commit", "rollback", "cleanup")


class StateACase(MigrationCase):
    """A device that runs main from before the rename (state A)."""

    def setUp(self) -> None:
        super().setUp()
        self.old_device("A")
        self.before = self.old_data()

    def old_data(self) -> dict[str, object]:
        return {old: legacy_samples.identity(self.root / old) for old in OLD_DATA}

    def run_steps(self, *steps: str) -> None:
        for step in steps:
            self.check(step, self.migrate(step) == 0, self.output)


class CheckTest(StateACase):
    """check looks and says. It changes nothing."""

    def test_check_changes_nothing(self) -> None:
        for steps in ((), ("prepare",), ("prepare", "commit")):
            self.run_steps(*steps)
            before = migration_device.snapshot(self.root)
            self.calls()
            for step in ("check", "status"):
                self.check(f"{step} after {steps}", self.migrate(step) == 0, self.output)
                self.check(f"{step} after {steps}: no change", self.changes == [])
            self.check(
                f"after {steps}: nothing changed", migration_device.snapshot(self.root) == before
            )
            self.check(f"after {steps}: no program started", self.calls() == [])

    def test_check_tells_the_next_step(self) -> None:
        self.migrate("check")
        self.check(
            "before prepare",
            "prepare would" in self.output and "next: prepare" in self.output,
            self.output,
        )
        self.run_steps("prepare")
        self.migrate("check")
        self.check("before commit", "host name fotorahmen -> aludra" in self.output, self.output)
        self.run_steps("commit")
        self.migrate("check")
        self.check("before cleanup", "remove /srv/fotorahmen" in self.output, self.output)


class SwitchTest(StateACase):
    """prepare and commit move the device. Data and settings come along."""

    def test_prepare_keeps_the_old_state(self) -> None:
        self.run_steps("prepare")
        self.check("the old state starts", booted(self) == "old")
        self.check("the old data are as they were", self.old_data() == self.before)
        users = (self.root / "etc/passwd").read_text()
        self.check(
            "the new users are there",
            all(f"\n{u}:" in users for u in ("aludra", "aludra-plugin", "aludra-convert")),
            users,
        )
        self.check("the old users too", "\nrahmen:" in users)
        self.check("the old state runs again", "fotorahmen-web.service" in self.active.read_text())

    def test_commit_brings_the_data(self) -> None:
        self.run_steps("prepare", "commit")
        self.check("the new state starts", booted(self) == "new")
        self.check("the old data are as they were", self.old_data() == self.before)
        old, new = self.root / "srv/fotorahmen", self.root / "srv/aludra"
        shared = [
            str(path.relative_to(old))
            for path in old.rglob("*")
            if path.is_file() and (new / path.relative_to(old)).stat().st_ino != path.stat().st_ino
        ]
        self.check(
            "every file of the data is the same file (no shrinking again)", shared == [], shared
        )
        settings = json.loads((self.root / "etc/aludra/settings.json").read_text())
        self.check("settings", settings["core"]["interval_s"] == 15, settings)
        self.check(
            "pinned photo", settings["core"]["pinned_photo"] == "card:Urlaub/bild2.jpg", settings
        )
        secrets = (self.root / "etc/aludra/secrets.json").stat().st_mode & 0o777
        self.check("the secrets stay for root alone", secrets == 0o600, oct(secrets))
        self.check("starts are kept", (new / "starts.jsonl").is_file())

    def test_second_runs_change_nothing(self) -> None:
        self.run_steps("prepare", "prepare", "commit")
        before = migration_device.snapshot(self.root)
        self.run_steps("commit")
        self.check("a second commit says it is done", "already" in self.output, self.output)
        self.check("... and changes nothing", migration_device.snapshot(self.root) == before)
        self.check("prepare after commit is refused", self.migrate("prepare") == 1, self.output)
        self.run_steps("rollback", "rollback")
        self.check("a second rollback says so", "nothing to roll back" in self.output, self.output)
        self.check("the old state starts", booted(self) == "old")

    def test_files_both_states_read_follow_the_switch(self) -> None:
        network = self.root / "etc/systemd/network"
        old_usb = (network / "10-usb.network").read_text()
        self.run_steps("prepare")
        self.check("prepare leaves them", (network / "10-usb.network").read_text() == old_usb)
        self.run_steps("commit")
        names = sorted(path.name for path in network.iterdir())
        self.check(
            "the networks of the new state",
            names == ["10-usb.network", "20-wifi.network", "30-cable.network"],
            names,
        )
        drop_ins = sorted(self.root.glob("etc/s*/**/fotorahmen.conf"))
        self.check("no drop-in of the old state is read", drop_ins == [], drop_ins)
        self.check(
            "the new ones are", (self.root / "etc/systemd/logind.conf.d/aludra.conf").is_file()
        )
        self.run_steps("rollback")
        self.check("back: the old networks", (network / "10-usb.network").read_text() == old_usb)
        for name, content in migration_device.OLD_SWITCHED.items():
            self.check(f"back: {name}", (self.root / name).read_text() == content)
        self.check(
            "back: no new drop-in",
            not (self.root / "etc/systemd/logind.conf.d/aludra.conf").exists(),
        )

    def test_host_name_of_the_owner_stays(self) -> None:
        (self.root / "etc/hostname").write_text("kueche\n")
        (self.root / "etc/hosts").write_text("127.0.0.1 localhost\n127.0.1.1 kueche fotorahmen\n")
        self.run_steps("prepare", "commit")
        self.check("own host name kept", (self.root / "etc/hostname").read_text() == "kueche\n")
        hosts = (self.root / "etc/hosts").read_text()
        self.check("only the old name is renamed", "127.0.1.1 kueche aludra" in hosts, hosts)

    def test_commit_copies_data_changed_since_prepare(self) -> None:
        self.run_steps("prepare")
        files.write_atomic(self.root / "srv/fotorahmen/photos/20261127-120000-000-neu.jpg", b"jpeg")
        self.run_steps("commit")
        self.check("said so", "copying them again" in self.output, self.output)
        self.check(
            "the new photo came along",
            (self.root / "srv/aludra/photos/20261127-120000-000-neu.jpg").is_file(),
        )


class RollbackTest(StateACase):
    """The way back: the old state as it was, whatever the new one did meanwhile."""

    def test_rollback_after_the_new_service_wrote(self) -> None:
        self.run_steps("prepare", "commit")
        new = self.root / "srv/aludra"
        files.write_atomic(self.root / "etc/aludra/settings.json", "{}")
        files.write_atomic(new / "photos/20261128-100000-000-neu.jpg", b"jpeg")
        for photo in sorted((new / "photos").iterdir())[:1]:
            photo.unlink()
        self.run_steps("rollback")
        self.check("the old state starts", booted(self) == "old")
        self.check(
            "the old data are exactly as before the migration", self.old_data() == self.before
        )
        self.check(
            "the new state is stopped",
            self.active.read_text().split() == [],
            self.active.read_text(),
        )
        self.run_steps("commit")
        self.check("and forward again", booted(self) == "new")

    def test_the_data_mounts_come_with_the_new_state_and_go_with_it(self) -> None:
        # noexec, nosuid, nodev for /etc/aludra and /srv/aludra.
        local_fs = self.root / "etc/systemd/system/local-fs.target.wants"
        mounts = ("etc-aludra.mount", "srv-aludra.mount")
        self.run_steps("prepare")
        self.check(
            "prepare places the units, switched off",
            all((self.root / "etc/systemd/system" / name).is_file() for name in mounts)
            and not any((local_fs / name).exists() for name in mounts),
        )
        self.run_steps("commit")
        self.check(
            "the new state mounts both",
            all((local_fs / name).is_symlink() for name in mounts) and booted(self) == "new",
        )
        self.run_steps("rollback")
        self.check(
            "the old state does without them",
            not any((local_fs / name).is_symlink() for name in mounts) and booted(self) == "old",
        )

    def test_resume_without_a_switch_does_nothing(self) -> None:
        before = migration_device.snapshot(self.root)
        self.run_steps("resume")
        self.check(
            "no switch to finish", "no switch" in self.output and self.changes == [], self.output
        )
        self.check("nothing changed", migration_device.snapshot(self.root) == before)


class CleanupTest(StateACase):
    """The old state goes for good. The backups only when asked."""

    def setUp(self) -> None:
        super().setUp()
        self.run_steps("prepare", "commit")

    def test_cleanup_waits_for_the_new_state_to_run(self) -> None:
        self.check(
            "refused", self.migrate("cleanup") == 1 and "does not run" in self.output, self.output
        )
        self.check("nothing removed", (self.root / "srv/fotorahmen").is_dir())

    def test_cleanup_removes_the_old_state(self) -> None:
        self.active.write_text("aludra.service\n")
        self.run_steps("cleanup")
        self.check("the new state starts", booted(self) == "new")
        left = list(self.root.rglob("*fotorahmen*"))
        self.check("nothing of the old name is left", left == [], left)
        named = [
            line.split(":")[0]
            for table in ("passwd", "group")
            for line in (self.root / "etc" / table).read_text().splitlines()
        ]
        old = [
            name for name in named if name in ("rahmen", "fotorahmen-plugin", "fotorahmen-convert")
        ]
        self.check("the old users and their groups are gone", old == [], named)
        fstab = (self.root / "etc/fstab").read_text().splitlines()
        expected = migration_device.FSTAB.splitlines()[:3]
        self.check("fstab lost only the old home in memory", fstab == expected, fstab)
        self.check("the backup is kept", (self.root / "root/sicherung-2026-11-20").is_dir())
        self.check(
            "the migration's own things are gone",
            not (self.root / "etc/aludra-migration").exists(),
        )
        self.check("the data are still there", any((self.root / "srv/aludra/photos").iterdir()))
        self.run_steps("status")
        self.check("the device is like a new one", "state: fresh" in self.output, self.output)
        removed = self.migrate("cleanup", "--remove-backups")
        self.check(
            "asked for: the backup goes",
            removed == 0 and not (self.root / "root/sicherung-2026-11-20").exists(),
        )


class OtherStatesTest(MigrationCase):
    """A new device, the first version, and what the migration does not know."""

    def test_a_new_device_needs_nothing(self) -> None:
        migration_device.new_device(self.root)
        before = migration_device.snapshot(self.root)
        for step in ("check", "status", "commit"):
            status = self.migrate(step)
            self.check(
                f"{step}: nothing to do",
                status == 0
                and (
                    "nothing" in self.output or "already" in self.output or "fresh" in self.output
                ),
                self.output,
            )
        self.check("prepare is refused", self.migrate("prepare") == 1, self.output)
        self.check("rollback is refused", self.migrate("rollback") == 1, self.output)
        self.check("nothing changed", migration_device.snapshot(self.root) == before)

    def test_first_version(self) -> None:
        self.old_device("V1")
        before = {old: legacy_samples.identity(self.root / old) for old in OLD_DATA}
        for step in ("prepare", "commit"):
            self.check(step, self.migrate(step) == 0, self.output)
        self.check("the new state starts", booted(self) == "new")
        settings = json.loads((self.root / "etc/aludra/settings.json").read_text())
        self.check(
            "the settings of version 1 were imported",
            settings["core"]["interval_s"] == 15,
            settings,
        )
        self.check("into the copy only", (self.root / "etc/fotorahmen/einstellungen.txt").is_file())
        after = {old: legacy_samples.identity(self.root / old) for old in OLD_DATA}
        self.check("the old data are as they were", after == before)
        self.check(
            "the photos have their new folder", any((self.root / "srv/aludra/photos").iterdir())
        )
        self.check(
            "the user of the converter is added",
            "\naludra-convert:" in (self.root / "etc/passwd").read_text(),
        )

    def test_an_unknown_state_is_refused(self) -> None:
        self.old_device("A")
        unit = self.root / "etc/systemd/system/fotorahmen-web.service"
        unit.write_text(unit.read_text().replace("-m frame_service", "/opt/other"))
        before = migration_device.snapshot(self.root)
        self.check(
            "check says it",
            self.migrate("check") == 1 and "no known version" in self.output,
            self.output,
        )
        self.check(
            "prepare refuses", self.migrate("prepare") == 1 and self.changes == [], self.output
        )
        self.check("nothing changed", migration_device.snapshot(self.root) == before)

    def test_new_directories_made_by_somebody_else(self) -> None:
        self.old_device("A")
        (self.root / "etc/aludra").mkdir()
        self.check(
            "prepare refuses",
            self.migrate("prepare") == 1 and "did not make it" in self.output,
            self.output,
        )

    def test_a_bundle_that_does_not_match_is_refused(self) -> None:
        self.old_device("A")
        changed = self.scratch / "bundle"
        shutil.copytree(bundle_folder(), changed)
        script = changed / "files/usr/local/bin/aludra-mount-card"
        script.write_text(script.read_text() + "# changed\n")
        status = self.migrate("prepare", "--bundle", str(changed))
        self.check("refused before any change", status == 1 and self.changes == [], self.output)
        self.check("names the file", "aludra-mount-card" in self.output, self.output)

    def test_two_runs_never_work_side_by_side(self) -> None:
        self.old_device("A")
        lock = self.root / "run/aludra-migration.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            status = self.migrate("prepare")
        self.check(
            "the second run is refused", status == 1 and "under way" in self.output, self.output
        )
        self.check("before any change", self.changes == [])

    def test_rollback_from_a_rescue_stick(self) -> None:
        self.old_device("A")
        for step in ("prepare", "commit"):
            self.check(step, self.migrate(step) == 0, self.output)
        shutil.rmtree(self.root / "run/systemd")  # mounted from a stick: no systemd runs there
        self.calls()
        self.check("prepare needs the running device", self.migrate("prepare") == 1, self.output)
        self.check("rollback", self.migrate("rollback") == 0, self.output)
        self.check("... without touching the system it runs on", self.calls() == [])
        left = sorted(path.name for path in (self.root / "run").iterdir())
        self.check("... and without leaving its lock on the disk of the device", left == [], left)
        self.check("the old state starts", booted(self) == "old")

    def test_the_browser_of_the_first_version_is_followed_by_the_display(self) -> None:
        self.old_device("V1")
        wants = self.root / migration_device.WANTS
        (wants / "fotorahmen-display.service").unlink()
        (wants / "fotorahmen-kiosk.service").symlink_to(
            "/etc/systemd/system/fotorahmen-kiosk.service"
        )
        for step in ("prepare", "commit"):
            self.check(step, self.migrate(step) == 0, self.output)
        self.check("the new state starts", booted(self) == "new")
        self.check("with the display", (wants / "aludra-display.service").is_symlink())
        self.check("back to the browser", self.migrate("rollback") == 0 and booted(self) == "old")
        self.check("... as it was", (wants / "fotorahmen-kiosk.service").is_symlink())
