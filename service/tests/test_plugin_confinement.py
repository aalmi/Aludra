"""The confinement of data parts: the plan of what is covered, and the kernel doing it.

The kernel part needs Linux and root. Anywhere else it runs itself in the tools container
(`display/tools/container.sh --namespaces`, Debian trixie like the device) if Docker is
there, and is skipped with a note if not. Exactly one of the two is loaded (`load_tests`), so
a run where the kernel tests ran, here or in the container, skips nothing.
"""

from __future__ import annotations

import os
import socket
import subprocess
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from frame_runner.confinement import plan

from service.frame_service.plugins import executor as executor_module
from service.frame_service.plugins.executor import Job, Outcome
from service.tests import confinement_support as support
from service.tests.confinement_support import ConfinedCase, kernel_available
from tests.lib import kernel_route

PROBE = """
    import _socket, json, os, pathlib

    def attempt(action):
        try:
            return action()
        except OSError as error:
            return type(error).__name__

    def unix(address):
        _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM).connect(address)
        return "connected"

    def fetch(request):
        hidden, port = request["hidden"], request["port"]
        pathlib.Path("own.txt").write_text("mine")
        raw = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        return {"data": {
            "ids": [os.getuid(), os.getgid(), os.getgroups()],
            "photo": attempt(lambda: pathlib.Path(hidden["photo"]).read_text()),
            "settings": attempt(lambda: pathlib.Path(hidden["settings"]).read_text()),
            "other": attempt(lambda: pathlib.Path(hidden["other"]).read_text()),
            "tmp": attempt(lambda: os.listdir(hidden["tmp"])),
            "write_tmp": attempt(lambda: pathlib.Path(hidden["tmp"], "x").write_text("x")),
            "own_folder": (pathlib.Path(request["plugin_dir"]) / "beside.txt").read_text(),
            "own_files": pathlib.Path("own.txt").read_text(),
            "raw_connect": attempt(lambda: raw.connect(("127.0.0.1", port))),
            "unix_path": attempt(lambda: unix(request["unix_path"])),
            "unix_abstract": attempt(lambda: unix(request["unix_abstract"])),
            "write_shm": attempt(lambda: pathlib.Path("/dev/shm/x").write_text("x")),
            "no_new_privs": pathlib.Path("/proc/self/status").read_text().count("NoNewPrivs:\\t1"),
        }}
"""
# Leaves a process behind in a session of its own that would write a file a second later.
ESCAPE = """
    import os, subprocess, sys

    def fetch(request):
        code = "import time; time.sleep(1); open('survivor.txt', 'w').write('x')"
        subprocess.Popen([sys.executable, "-c", code], start_new_session=True)
        return {"data": {"first": os.getpid()}}
"""
# The first process, which the group of the starter does not hold, outlives the time limit.
LEAVER = """
    import os, pathlib, time

    def fetch(request):
        pathlib.Path("started.txt").write_text(f"{os.getsid(0)} {os.getpgid(0)}")
        time.sleep(request["sleep"])
        pathlib.Path("survivor.txt").write_text("x")
        return {"data": {}}
"""

# Ends its starter with a signal to their group, leaves the session and sleeps past any limit.
STARTER_KILLER = """
    import os, signal, time

    def fetch(request):
        os.kill(0, signal.SIGTERM)
        try:
            os.setsid()
        except OSError:
            pass  # it leads a session already
        time.sleep(60)
        return {"data": {}}
"""

# Tries to end a process of its own account that runs outside its namespace.
SIGNALLER = """
    import os, signal

    def fetch(request):
        other = request["other"]
        try:
            os.kill(other, signal.SIGTERM)
        except OSError as error:
            sent = type(error).__name__
        else:
            sent = "sent"
        return {"data": {"listed": os.path.exists(f"/proc/{other}"), "signal": sent}}
"""
# Numbers a data part has in its own namespace are small (itself and its threads).
OUTSIDE_NUMBERS_FROM = 100


class Plan(unittest.TestCase):
    """Which directories are covered and what is bound back into them."""

    def test_kept_directories_are_bound_back_into_the_cover(self) -> None:
        found = plan(
            ["/srv/frame", "/run/frame", "/etc/frame", "/scratch"],
            ["/srv/frame/plugins/own", "/run/frame/files/own", "/usr/lib/plugins/x"],
        )
        self.assertEqual(
            found,
            [
                ("/etc/frame", []),
                ("/run/frame", ["/run/frame/files/own"]),
                ("/scratch", []),
                ("/srv/frame", ["/srv/frame/plugins/own"]),
            ],
        )

    def test_nested_and_kept_directories_are_not_covered_twice(self) -> None:
        found = plan(["/srv/frame/photos", "/srv/frame", "/run/own", "/run/own/sub/"], ["/run/own"])
        self.assertEqual(found, [("/srv/frame", [])])

    def test_kept_directory_inside_another_kept_one_needs_no_binding(self) -> None:
        found = plan(["/srv"], ["/srv/a/b", "/srv/a", "/srv/../srv/c"])
        self.assertEqual(found, [("/srv", ["/srv/a", "/srv/c"])])


class Kernel(ConfinedCase):
    """A data part confined by the kernel, as on the device."""

    def setUp(self) -> None:
        """Build the device with secrets in the covered folders and the probe plugin."""
        super().setUp()
        self.hidden = {
            "photo": self.file("srv/photos/secret.jpg"),
            "settings": self.file("etc/settings.json"),
            "other": self.file("run/frame/plugin-files/other/file"),
            "tmp": str(self.file("tmp/scratch").parent),
        }

    def unix_listeners(self) -> tuple[str, str]:
        """Listen on a socket in /run open to all, like those of systemd, and on an abstract one."""
        name = f"aludra-probe-{os.getpid()}"
        found = []
        for address in (f"/run/{name}.sock", f"\0{name}"):
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.addCleanup(listener.close)
            listener.bind(address)
            listener.listen(1)
            found.append(address)
        Path(found[0]).chmod(0o666)
        self.addCleanup(Path(found[0]).unlink)
        return found[0], found[1]

    def test_data_part_sees_only_its_own_and_reaches_nothing_by_itself(self) -> None:
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        threading.Thread(target=listener.accept, daemon=True).start()
        sockets = self.unix_listeners()
        job = self.job("probe", PROBE)
        (job.directory / "beside.txt").write_text("next to source.py", encoding="utf-8")
        job.request.update(
            unix_path=sockets[0],
            unix_abstract=sockets[1],
            hidden={name: str(path) for name, path in self.hidden.items()},
            port=listener.getsockname()[1],
            plugin_dir=str(job.directory),
        )
        outcome = self.executor().run(job)
        self.assertIsNotNone(outcome.result, outcome.error)
        seen: dict[str, Any] = (outcome.result or {})["data"]
        self.assertEqual(seen["ids"], [self.account.pw_uid, self.account.pw_gid, []])
        for name in ("photo", "settings", "other"):
            self.assertEqual(seen[name], "FileNotFoundError", name)
        self.assertEqual((seen["tmp"], seen["write_tmp"]), ([], "OSError"))
        self.assertEqual((seen["own_folder"], seen["own_files"]), ("next to source.py", "mine"))
        self.assertEqual(seen["raw_connect"], "OSError", "no network of its own")
        self.assertEqual(seen["unix_path"], "FileNotFoundError", "/run is covered")
        self.assertEqual(seen["unix_abstract"], "ConnectionRefusedError", "other network")
        self.assertEqual(seen["write_shm"], "OSError", "shared memory is covered")
        self.assertEqual(seen["no_new_privs"], 1)
        self.assertEqual((self.files_dir / "own.txt").read_text(encoding="utf-8"), "mine")

    def test_nothing_the_data_part_started_outlives_it(self) -> None:
        mark = self.files_dir / "survivor.txt"
        # An account of its own: the limit of processes counts per account, and other
        # containers on the same machine may run many processes as nobody.
        alone = mock.Mock(pw_uid=47_011, pw_gid=47_011)
        outcome = self.executor(alone).run(self.job("escape", ESCAPE))
        self.assertIsNotNone(outcome.result, outcome.error)
        self.assertEqual((outcome.result or {})["data"]["first"], 1, "process 1 of its own")
        time.sleep(2.5)  # the escaped process would leave its mark now
        self.assertFalse(mark.exists(), "a process in a session of its own was ended too")

    def test_first_process_in_a_session_of_its_own_ends_at_the_time_limit(self) -> None:
        alone = mock.Mock(pw_uid=47_012, pw_gid=47_012)
        # It sleeps well beyond the limit of 2 s: ending it takes a moment on a busy machine, and
        # a sleep as long as the limit was over before that.
        outcome = self.executor(alone, 2).run(self.job("leaver", LEAVER, {"sleep": 4}))
        self.assertIn("no answer within", outcome.error)
        session = (self.files_dir / "started.txt").read_text(encoding="utf-8")
        self.assertEqual(session, "1 1", "its own session and group: not those of the starter")
        time.sleep(4)  # a survivor would wake up now and leave its mark
        self.assertFalse((self.files_dir / "survivor.txt").exists(), "it was ended")

    def starter_killer(self, uid: int, stand_in: str = "") -> Outcome:
        """Run the data part that signals its group, time limit 2 s, as the account `uid`.

        `stand_in`: what the first process does in place of standing alone (the counter-proofs).
        """
        self.addCleanup(support.end_processes_of, uid)
        executor = self.executor(mock.Mock(pw_uid=uid, pw_gid=uid), 2)
        job = self.job("killer", STARTER_KILLER)
        if not stand_in:
            return executor.run(job)
        starter = self.weakened(executor_module.RUNNER, stand_in)
        with mock.patch.object(executor_module, "RUNNER", starter):
            return executor.run(job)

    def test_a_signal_to_the_group_does_not_reach_the_starter(self) -> None:
        outcome = self.starter_killer(47_015)
        self.assertIn("no answer within 2 s", outcome.error, "the starter lived to the limit")
        self.assertTrue(support.nothing_left_of(47_015), "ended at the time limit")

    def test_a_data_part_whose_starter_has_ended_is_ended_with_the_run(self) -> None:
        # As before in the session of its starter, which its signal ends: the handle alone holds.
        outcome = self.starter_killer(47_016, support.SAME_SESSION)
        self.assertIn("ended with status -15", outcome.error, "the starter was ended")
        self.assertTrue(support.nothing_left_of(47_016), "ended through its handle")

    def test_counter_proof_without_session_and_handle_it_outlives_the_time_limit(self) -> None:
        outcome = self.starter_killer(47_017, support.NO_HANDLE)
        self.assertIn("ended with status -15", outcome.error, "the starter was ended")
        time.sleep(3)  # past the time limit of 2 s
        self.assertTrue(support.processes_of(47_017), "nobody ended the data part")

    def same_account_process(self, account: Any) -> subprocess.Popen[bytes]:
        """Start a process of the plugin account whose number no confined process has itself."""
        while True:
            ids = {"user": account.pw_uid, "group": account.pw_gid}
            other = subprocess.Popen(["sleep", "60"], **ids)
            self.addCleanup(other.wait)
            self.addCleanup(other.kill)
            if other.pid >= OUTSIDE_NUMBERS_FROM:
                return other

    def test_a_data_part_cannot_signal_another_process_of_its_account(self) -> None:
        # All data parts share one account, but each has process numbers of its own.
        alone = mock.Mock(pw_uid=47_014, pw_gid=47_014)
        other = self.same_account_process(alone)
        outcome = self.executor(alone).run(self.job("signaller", SIGNALLER, {"other": other.pid}))
        self.assertIsNotNone(outcome.result, outcome.error)
        seen = (outcome.result or {})["data"]
        self.assertEqual(seen, {"listed": True, "signal": "ProcessLookupError"})
        self.assertIsNone(other.poll(), "the other process lives on")

    def test_failed_confinement_keeps_the_plugin_from_running(self) -> None:
        # A folder to bind back that is not there: the step fails before anything is loaded.
        missing = self.root / "srv/plugins/missing"
        outcome = self.executor().run(Job(missing, "fetch", {}, (), self.files_dir))
        self.assertIsNone(outcome.result)
        self.assertIn("not confined", outcome.error)
        self.assertFalse(outcome.not_loadable, "the plugin is not to blame")


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to make namespaces."""

    def test_kernel_tests_pass_in_the_container(self) -> None:
        names = [name for name in dir(Kernel) if name.startswith("test_")]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the plan, and the kernel tests either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(loader, (Plan,), Kernel, InContainer, kernel_available())
