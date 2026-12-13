"""The migration a second time: prepare with a newer bundle, and the cleanup beside the new state.

A second prepare must leave nothing of the bundle before that the newer one does not have. The
cleanup must not write while the new service can close the write-protected system.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from migration.aludra_migrate import layout
from tests.lib.temp import temp_dir
from tests.system.migration_case import MigrationCase, Stop, booted, bundle_folder

# Files only the older bundle has: a script placed at prepare, a file placed at the switch, and
# one of the old state that only the older bundle switched.
GONE_SCRIPT = "usr/local/bin/aludra-gone"
GONE_SWITCHED = "etc/aludra-gone.conf"
GONE_OLD = "etc/default/aludra-gone"


def older_bundle(folder: Path) -> Path:
    """Return a copy of the bundle with three files more, its manifest to match."""
    copy = folder / "older"
    shutil.copytree(bundle_folder(), copy, symlinks=True)
    manifest = json.loads((copy / "manifest.json").read_text(encoding="utf-8"))
    for path, text in (
        (GONE_SCRIPT, "#!/bin/sh\n"),
        (GONE_SWITCHED, "new = yes\n"),
        (GONE_OLD, "new = yes\n"),
    ):
        placed = copy / "files" / path
        placed.parent.mkdir(parents=True, exist_ok=True)
        placed.write_text(text, encoding="utf-8")
        digest = hashlib.sha256(placed.read_bytes()).hexdigest()
        manifest["files"][path] = {"sha256": digest, "mode": 0o755}
    (copy / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return copy


class SecondPrepareTest(MigrationCase):
    """prepare with a newer bundle after one with an older."""

    def test_nothing_of_the_older_bundle_stays(self) -> None:
        self.old_device("A")
        (self.root / GONE_OLD).parent.mkdir(parents=True, exist_ok=True)
        (self.root / GONE_OLD).write_text("old = yes\n")
        older = older_bundle(temp_dir(self))
        self.check("prepare, older", self.migrate("prepare", bundle=older) == 0, self.output)
        self.check("its script is placed", (self.root / GONE_SCRIPT).is_file())
        self.check("prepare, newer", self.migrate("prepare") == 0, self.output)
        self.check("the script the newer one lacks is gone", not (self.root / GONE_SCRIPT).exists())
        store = self.root / layout.SWITCHED.lstrip("/")
        kept = sorted(str(path.relative_to(store)) for path in store.rglob("*aludra-gone*"))
        self.check("nothing is kept for the switch of its files", kept == [], kept)
        self.check("commit", self.migrate("commit") == 0, self.output)
        self.check("the new state starts", booted(self) == "new")
        self.check(
            "a file of the bundle before is not placed",
            not (self.root / GONE_SWITCHED).exists(),
        )
        self.check(
            "a file of the old state only the bundle before switched stays as it was",
            (self.root / GONE_OLD).read_text() == "old = yes\n",
        )

    def test_a_cut_second_prepare_is_no_complete_one(self) -> None:
        self.old_device("A")
        self.check("prepare", self.migrate("prepare") == 0, self.output)
        # The step is cut where it has just withdrawn the record of the prepare before.
        for number in range(1, 10):
            with self.assertRaises(Stop) as cut:
                self.migrate("prepare", stop_at=number)
            if str(cut.exception) == f"remove {layout.RECORD}":
                break
        with self.assertRaises(Stop):
            self.migrate("prepare", stop_at=number + 1)
        self.migrate("status")
        self.check("being prepared, not prepared", "preparing" in self.output, self.output)
        self.check("commit waits", self.migrate("commit") == 1, self.output)
        self.check("the old state starts", booted(self) == "old")


class CleanupBesideTheServiceTest(MigrationCase):
    """The new service closes the system after its writes. The cleanup writes without it."""

    def test_the_new_state_is_stopped_while_the_cleanup_writes(self) -> None:
        self.old_device("A")
        for step in ("prepare", "commit"):
            self.check(step, self.migrate(step) == 0, self.output)
        running = "aludra-display.service\naludra.service\n"
        self.active.write_text(running)
        self.calls()
        self.check("cleanup", self.migrate("cleanup") == 0, self.output)
        calls = self.calls()
        stop = "systemctl stop aludra-display.service aludra.service"
        start = "systemctl start aludra-display.service aludra.service"
        order = [calls.index(call) for call in (stop, "mount -o remount,rw /") if call in calls]
        order += [calls.index(call) for call in ("mount -o remount,ro /", start) if call in calls]
        self.check(
            "stopped before the system is opened, started after it is closed",
            len(order) == 4 and order == sorted(order),
            calls,
        )
        self.check("... and running again", self.active.read_text() == running)
