"""The migration apart from the login, its order of writing, and what it refuses or names."""

from __future__ import annotations

import contextlib
import io
import json
import os
import signal
import sys
from pathlib import Path
from unittest import mock

from migration.aludra_migrate import busy, cli, detach, layout, switch
from migration.aludra_migrate.host import Host
from tests.lib.temp import temp_dir
from tests.system.migration_case import MigrationCase, booted, bundle_folder

RECORD = "write " + layout.RECORD
SYNC = "sync the file systems"


class Replaced(BaseException):
    """os.execvp was called: the process would be gone here."""


class OrderTest(MigrationCase):
    """What prepare and commit vouch for is on the disk before they say so."""

    def setUp(self) -> None:
        super().setUp()
        self.old_device("A")

    def test_prepare_syncs_before_it_records(self) -> None:
        self.check("prepare", self.migrate("prepare") == 0, self.output)
        at = self.changes.index(RECORD)
        self.check("sync directly before the record", self.changes[at - 1] == SYNC, self.changes)
        copies = [n for n, change in enumerate(self.changes) if change.startswith("copy ")]
        self.check("... after every copy", copies and max(copies) < at - 1, self.changes)

    def test_commit_syncs_a_new_copy_before_it_records(self) -> None:
        self.check("prepare", self.migrate("prepare") == 0, self.output)
        (self.root / "srv/fotorahmen/photos/neu.jpg").write_bytes(b"jpeg")
        self.check("commit", self.migrate("commit") == 0, self.output)
        at = self.changes.index(RECORD)
        self.check("sync directly before the record", self.changes[at - 1] == SYNC, self.changes)


class ApartTest(MigrationCase):
    """On the device a changing step runs as a system service, so SSH cannot take it along."""

    def setUp(self) -> None:
        super().setUp()
        self.old_device("A")

    def test_which_steps_go_apart(self) -> None:
        with mock.patch.dict(os.environ, {detach.APART: ""}):
            for step in detach.STEPS:
                self.check(f"{step} on the device", detach.needed(step, on_device=True))
                self.check(f"{step} from a stick", not detach.needed(step, on_device=False))
            for step in ("check", "status", "resume"):
                self.check(f"{step} stays", not detach.needed(step, on_device=True))
        with mock.patch.dict(os.environ, {detach.APART: "1"}):
            self.check("not twice", not detach.needed("prepare", on_device=True))

    def test_the_step_starts_itself_under_systemd(self) -> None:
        started: list[list[str]] = []

        def replace(program: str, command: list[str]) -> None:
            started.append([program, *command])
            raise Replaced

        environment = {detach.APART: ""}
        with (
            mock.patch.object(os, "geteuid", return_value=0),
            mock.patch.object(os, "execvp", replace),
            mock.patch.dict(os.environ, environment),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.suppress(Replaced),
        ):
            cli.main(["prepare", "--bundle", "relative/bundle"], Host(self.root))
        self.check("replaced by systemd-run", len(started) == 1, started)
        program, command = started[0][0], started[0][1:]
        self.check("systemd-run", program == "systemd-run" == command[0], started)
        for option in ("--unit=aludra-migration", "--wait", "--pipe", "--same-dir"):
            self.check(f"with {option}", option in command, command)
        self.check("marked as apart", f"--setenv={detach.APART}=1" in command, command)
        self.check("the same Python", sys.executable in command, command)
        bundle = command[command.index("prepare") :]
        expected = str(Path("relative/bundle").resolve())
        self.check("the bundle named absolutely, last", bundle[-2:] == ["--bundle", expected])

    def test_a_signal_mid_prepare_starts_the_old_state_again(self) -> None:
        for signal_number in (signal.SIGHUP, signal.SIGTERM):
            self.check("still old", self.signalled("prepare", signal_number) == 1, self.output)
            running = self.active.read_text()
            self.check(f"{signal_number!r}: the frame runs again", "fotorahmen-web" in running)
            self.check(f"{signal_number!r}: says why", "stopped by signal" in self.output)
            self.check(f"{signal_number!r}: the old state starts", booted(self) == "old")

    def test_a_signal_before_the_intent_keeps_the_old_state_running(self) -> None:
        self.check("prepare", self.migrate("prepare") == 0, self.output)
        self.check("commit stopped", self.signalled("commit", signal.SIGTERM) == 1, self.output)
        self.check("the frame runs again", "fotorahmen-web" in self.active.read_text())
        self.check("the old state starts", booted(self) == "old")

    def test_a_signal_right_after_the_intent_leaves_the_old_state_stopped(self) -> None:
        self.check("prepare", self.migrate("prepare") == 0, self.output)
        begin = switch.begin

        def begin_then_signal(host: Host, towards: str) -> None:
            begin(host, towards)
            os.kill(os.getpid(), signal.SIGTERM)

        with mock.patch.object(switch, "begin", begin_then_signal):
            status = self.signalled("commit", signal.SIGTERM, at=0)
        self.check("commit stopped", status == 1 and "stopped by signal" in self.output)
        self.check("the switch is decided", (self.root / layout.INTENT.lstrip("/")).is_file())
        self.check("the old state is not started again", self.active.read_text() == "")
        self.check("the next start finishes the switch", booted(self) == "new")

    def test_a_signal_mid_cleanup_starts_the_new_state_again(self) -> None:
        for step in ("prepare", "commit"):
            self.check(step, self.migrate(step) == 0, self.output)
        running = "aludra-display.service\naludra.service\n"
        self.active.write_text(running)
        self.check("cleanup stopped", self.signalled("cleanup", signal.SIGTERM) == 1, self.output)
        self.check("says why", "stopped by signal" in self.output, self.output)
        self.check("the frame runs again", self.active.read_text() == running)
        self.check("the new state starts", booted(self) == "new")
        self.check("cleanup again completes", self.migrate("cleanup") == 0, self.output)
        self.check("still the new state", booted(self) == "new")
        self.migrate("status")
        self.check("nothing of the old state is left", "state: fresh" in self.output, self.output)

    def signalled(self, step: str, number: signal.Signals, at: int = 4) -> int:
        """Run a step and send this process a signal before its change number `at`."""
        host = Host(self.root)
        changes: list[str] = []

        def before(description: str) -> None:
            changes.append(description)
            if len(changes) == at:  # the fourth: after the units were stopped
                os.kill(os.getpid(), number)

        host.before_change = before
        said = io.StringIO()
        argv = [step, "--root", str(self.root), "--bundle", str(bundle_folder())]
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            status = cli.main(argv, host)
        self.output = said.getvalue()
        return status

    def test_output_outlives_the_terminal(self) -> None:
        log = temp_dir(self) / "log"

        class Gone(io.StringIO):
            def write(self, _text: str) -> int:
                raise OSError(5, "Input/output error")

        with (
            mock.patch.object(sys, "stdout", Gone()),
            mock.patch.object(sys, "stderr", Gone()),
            detach.keep_output("prepare", log),
        ):
            print("still going")
            print("to the end", file=sys.stderr)
        written = log.read_text()
        self.check("the log has it all", "still going\nto the end\n" in written, written)


class RefusedTest(MigrationCase):
    """Damaged files of the migration and too little room end in a message, not a traceback."""

    def setUp(self) -> None:
        super().setUp()
        self.old_device("A")

    def test_a_damaged_record(self) -> None:
        self.check("prepare", self.migrate("prepare") == 0, self.output)
        for content in ('{"format": 1}', "[]", '{"format": 1, "old_links": [1]}'):
            (self.root / layout.RECORD.lstrip("/")).write_text(content)
            for step in ("status", "commit"):
                status = self.migrate(step)
                said = status == 1 and layout.RECORD in self.output
                self.check(f"{step} with {content}", said, self.output)

    def test_a_damaged_manifest(self) -> None:
        bundle = temp_dir(self) / "bundle"
        bundle.mkdir()
        for manifest in (
            {"format": 1},
            {"format": 1, "files": {"a": {}}},
            {"format": 1, "files": 3},
        ):
            (bundle / "manifest.json").write_text(json.dumps(manifest))
            status = self.migrate("prepare", "--bundle", str(bundle))
            self.check(f"{manifest}", status == 1 and "damaged" in self.output, self.output)
            self.check(f"{manifest}: nothing changed", self.changes == [])

    def test_prepare_checks_the_room_itself(self) -> None:
        tiny = os.statvfs_result((4096, 4096, 100, 10, 10, 100, 50, 50, 0, 255))
        with mock.patch.object(os, "statvfs", return_value=tiny):
            status = self.migrate("prepare")
        self.check("refused", status == 1 and "too little room" in self.output, self.output)
        self.check("before any change", self.changes == [], self.changes)
        self.check("the frame still runs", "fotorahmen-web" in self.active.read_text())


class BusyTest(MigrationCase):
    """When / stays writable, the processes that hold it are named."""

    def test_holders_are_named(self) -> None:
        work = temp_dir(self)
        proc, device = work / "proc", work.stat().st_dev
        written, gone = work / "settings.json", work / "libold.so (deleted)"
        for path in (written, gone, work / "read.txt"):
            path.write_text("x")
        processes = {
            "10": ("service", written, "0100001"),
            "11": ("reader", work / "read.txt", "0"),
        }
        processes["12"] = ("player", gone, "0")
        for pid, (name, target, flags) in processes.items():
            folder = proc / pid
            (folder / "fd").mkdir(parents=True)
            (folder / "fdinfo").mkdir()
            (folder / "comm").write_text(name + "\n")
            (folder / "fd/3").symlink_to(target)
            (folder / "fdinfo/3").write_text(f"pos:\t0\nflags:\t{flags}\n")
            (folder / "maps").write_text("")
        mapped = (
            f"7f-80 r-xp 0 {os.major(device):02x}:{os.minor(device):02x} 9 /usr/lib/x.so (deleted)"
        )
        (proc / "11/maps").write_text(mapped + "\n")
        said = busy.explain(device, proc)
        self.check("writing", f"service (10): {written} (open for writing)" in said, said)
        self.check("removed", "player (12): " + str(work / "libold.so") + " (removed" in said, said)
        self.check("mapped", "reader (11): /usr/lib/x.so (removed, still in use)" in said, said)
        self.check("only reading is fine", "read.txt" not in said, said)
        self.check("nothing found", "no process" in busy.explain(device, work / "empty"))
