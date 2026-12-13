"""Tests of the runner process of data parts and of the executor that starts it."""

from __future__ import annotations

import contextlib
import io
import json
import os
import pwd
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.plugins import executor as executor_module
from service.frame_service.plugins.executor import (
    ANSWER_LIMIT_BYTES,
    ERROR_MAX,
    FILE_LIMIT_BYTES,
    FILES_REMOVED,
    PLUGIN_USER,
    RUNNER,
    Executor,
    Job,
    Outcome,
)
from service.tests.plugin_support import write_plugin
from service.tests.runner_support import (
    ECHO,
    HANG_WITH_CHILD,
    SURROUNDINGS,
    RunnerCase,
    alive,
)
from tests.lib.waiting import wait_until


class Results(RunnerCase):
    """What a data part returns, prints or raises becomes an outcome and nothing else."""

    def test_good_plugin_gets_its_request_and_returns_its_result(self) -> None:
        request = {"settings": {"city": "Musterstadt"}, "previous": None, "text": "Grüße ☀"}
        outcome = self.run_plugin(ECHO, request)
        self.assertEqual(outcome, Outcome(result={"data": {"got": request}}))

    def test_sibling_module_is_imported_relatively(self) -> None:
        source = "from . import helper\n\ndef fetch(request):\n    return {'data': helper.DATA}\n"
        outcome = self.run_plugin(source, modules={"helper.py": "DATA = {'from': 'helper'}\n"})
        self.assertEqual(outcome.result, {"data": {"from": "helper"}})

    def test_search_is_called_by_its_name(self) -> None:
        source = ECHO + "def search(request):\n    return {'results': [request['query']]}\n"
        outcome = self.run_plugin(source, {"query": "acme"}, function="search")
        self.assertEqual(outcome.result, {"results": ["acme"]})
        self.assertTrue(self.failure(ECHO, function="search").not_loadable)

    def test_printing_does_not_corrupt_the_answer(self) -> None:
        source = """
            import os, sys
            print('{"ok": true, "result": {"data": {"forged": 1}}}')

            def fetch(request):
                print("noise " * 1000)
                sys.stdout.write('{"ok": false}')
                sys.stdout.flush()
                os.write(1, b"x" * 3_000_000)
                print("more noise", file=sys.stderr)
                return {"data": {"true": 1}}
        """
        self.assertEqual(self.run_plugin(source), Outcome(result={"data": {"true": 1}}))

    def test_exception_is_named_in_the_error(self) -> None:
        outcome = self.failure("def fetch(request):\n    raise LookupError('no such station')\n")
        self.assertEqual(outcome.error, "LookupError: no such station")
        self.assertFalse(outcome.not_loadable)
        long = self.failure("def fetch(request):\n    raise ValueError('x' * 5000)\n")
        self.assertEqual(len(long.error), ERROR_MAX)

    def test_result_that_is_no_json_or_no_object_is_a_failure(self) -> None:
        unserialisable = self.failure("def fetch(request):\n    return {'data': {1, 2}}\n")
        self.assertIn("TypeError", unserialisable.error)
        self.assertIn("not JSON serializable", unserialisable.error)
        for returned in ("[1, 2]", "'text'", "None", "7"):
            outcome = self.failure(f"def fetch(request):\n    return {returned}\n")
            self.assertFalse(outcome.not_loadable, returned)

    def test_plugin_that_cannot_be_loaded_is_marked_so(self) -> None:
        broken = self.failure("def fetch(request:\n")
        self.assertIn("SyntaxError", broken.error)
        missing = self.failure("def other(request):\n    return {}\n")
        self.assertEqual(missing.error, "ImportError: source.py has no function fetch()")
        raising = self.failure("import nonexistent_module_of_the_test\n")
        self.assertIn("ModuleNotFoundError", raising.error)
        no_function = self.failure("fetch = 5\n")
        self.assertEqual(
            [o.not_loadable for o in (broken, missing, raising, no_function)], [True] * 4
        )

    def test_process_that_ends_without_answer_is_a_failure(self) -> None:
        outcome = self.failure("import os\n\ndef fetch(request):\n    os._exit(7)\n")
        self.assertIn("ended with status 7", outcome.error)
        self.assertFalse(outcome.not_loadable)
        left = self.failure("import sys\n\ndef fetch(request):\n    sys.exit(3)\n")
        self.assertFalse(left.not_loadable)

    def test_runner_without_plugin_directory_explains_itself(self) -> None:
        done = subprocess.run([sys.executable, "-I", str(RUNNER)], capture_output=True, check=False)
        self.assertEqual(done.returncode, 64)
        self.assertIn(b"plugin_runner.py <plugin directory>", done.stderr)


class Limits(RunnerCase):
    """Time, output, files and memory of a data part are bounded."""

    def test_busy_loop_ends_at_the_time_limit(self) -> None:
        self.executor.time_limit_s = 1
        started = time.monotonic()
        outcome = self.failure("def fetch(request):\n    while True:\n        pass\n")
        self.assertEqual(outcome.error, "no answer within 1 s")
        self.assertTrue(1 <= time.monotonic() - started < 10)

    def test_sleeping_plugin_and_its_child_are_gone_after_the_time_limit(self) -> None:
        self.executor.time_limit_s = 1
        outcome = self.failure(HANG_WITH_CHILD, {"hang": True})
        self.assertEqual(outcome.error, "no answer within 1 s")
        plugin, child = (int(pid) for pid in (self.files_dir / "pids").read_text().split())
        self.assertFalse(alive(plugin))
        self.assertTrue(wait_until(lambda: not alive(child), timeout=10))

    def test_a_data_part_nobody_ends_ends_by_itself(self) -> None:
        directory = write_plugin(
            self.root / "alone", "probe", "def fetch(request):\n    while True:\n        pass\n"
        )
        order = {"function": "fetch", "request": {}, "limits": {"cpu_seconds": 1}, "network": []}
        # Started as the executor starts it, but nobody waits for it: as after a hard stop.
        process = subprocess.Popen(
            [sys.executable, "-I", str(RUNNER), str(directory)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        self.addCleanup(process.kill)  # harmless once it has ended
        process.communicate(json.dumps(order).encode(), timeout=30)
        self.assertNotEqual(process.returncode, 0, "ended by the limit of processor time")
        job = Job(directory, "fetch", {}, (), self.files_dir)
        self.assertEqual(self.executor._order(job, 0, 0)["limits"]["cpu_seconds"], 20 + 5)

    def test_child_left_behind_by_a_finished_plugin_is_killed(self) -> None:
        self.assertEqual(self.run_plugin(HANG_WITH_CHILD).result, {"data": {}})
        child = int((self.files_dir / "pids").read_text().split()[1])
        self.assertTrue(wait_until(lambda: not alive(child), timeout=10))

    def test_flood_on_standard_output_is_a_failure(self) -> None:
        source = """
            import os

            def fetch(request):
                while True:
                    os.write(1, b"x" * 1_000_000)
        """
        self.executor.time_limit_s = 15
        self.assertNotIn(
            "no answer within", self.failure(source).error
        )  # stopped by the file limit

    def test_writing_to_the_answer_channel_directly_is_a_failure(self) -> None:
        source = """
            import os

            def fetch(request):
                for descriptor in range(3, 30):
                    try:
                        os.write(descriptor, request["text"].encode() * request["times"])
                    except OSError:
                        pass  # not open
                return {"data": {}}
        """
        flooded = self.failure(source, {"text": "x" * 1000, "times": 2000})
        self.assertEqual(flooded.error, "the answer is too large")
        garbled = self.failure(source, {"text": "junk", "times": 1})
        self.assertIn("ended with status 0", garbled.error)

    def test_result_over_the_answer_limit_is_not_read_completely(self) -> None:
        source = "def fetch(request):\n    return {'data': {'big': 'x' * request['size']}}\n"
        with mock.patch.object(executor_module, "_head", wraps=executor_module._head) as tail:
            outcome = self.failure(source, {"size": 5_000_000})
        self.assertEqual(outcome.error, "the answer is too large")
        self.assertEqual(tail.call_args[0][1], ANSWER_LIMIT_BYTES + 1)
        with io.BytesIO(b"x" * 1_000_000) as file:
            self.assertEqual(len(executor_module._head(file, ANSWER_LIMIT_BYTES + 1)), 400_001)
        fitting = self.run_plugin(source, {"size": ANSWER_LIMIT_BYTES - 1000})
        self.assertEqual(len((fitting.result or {})["data"]["big"]), ANSWER_LIMIT_BYTES - 1000)

    def test_file_over_the_file_limit_cannot_be_written(self) -> None:
        source = """
            def fetch(request):
                with open("big", "wb") as file:
                    for _ in range(12):
                        file.write(b"x" * 1_000_000)
                return {"data": {}}
        """
        outcome = self.failure(source)
        self.assertIn("File too large", outcome.error)  # Python ignores SIGXFSZ: an OSError
        self.assertLessEqual((self.files_dir / "big").stat().st_size, FILE_LIMIT_BYTES)

    def test_storing_too_much_stops_the_run_long_before_its_time_limit(self) -> None:
        source = """
            import time

            def fetch(request):
                for number in range(request["files"]):
                    with open(f"file-{number}", "wb") as file:
                        file.write(b"x" * request["size"])
                time.sleep(60)
        """
        self.executor.time_limit_s = 30
        for files, size in ((20, 1_000_000), (600, 0)):
            started = time.monotonic()
            outcome = self.failure(source, {"files": files, "size": size})
            self.assertEqual(outcome.error, FILES_REMOVED, (files, size))
            self.assertLess(time.monotonic() - started, 10)
            self.assertFalse(self.files_dir.exists(), "and nothing of it waits for the next run")

    def test_process_that_cannot_be_started_is_a_failure(self) -> None:
        with mock.patch.object(subprocess, "Popen", side_effect=OSError("no more processes")):
            outcome = self.failure(ECHO)
        self.assertEqual(outcome.error, "could not be started: no more processes")


class Surroundings(RunnerCase):
    """What the process of a data part is given: environment, directory, account."""

    def seen(self, test: bool) -> dict[str, Any]:
        self.executor = Executor(test, self.root / "scratch", time_limit_s=20)
        self.files_dir.mkdir()
        (self.files_dir / "sneaky.py").write_text("", encoding="utf-8")
        handed = {
            "ALUDRA_SOURCE": "http://127.0.0.1:1/",
            "SECRET_TOKEN": "s3cret",
            "TZ": "Europe/Berlin",
        }
        with mock.patch.dict(os.environ, {**handed, "PYTHONPATH": str(Path.cwd())}):
            data: dict[str, Any] = (self.run_plugin(SURROUNDINGS).result or {})["data"]
        return data

    def test_environment_and_directory_in_test_mode(self) -> None:
        seen = self.seen(test=True)
        own = {"__CF_USER_TEXT_ENCODING", "LC_CTYPE"}  # set by macOS and by Python themselves
        names = set(seen["env"]) - own
        self.assertEqual(
            {name for name in names if not name.startswith("ALUDRA_")},
            {"PATH", "LANG", "HOME", "TMPDIR", "TZ", "MALLOC_ARENA_MAX"},
        )
        # Without these a data part under 256 MB of address space ran out of room for threads.
        self.assertEqual(seen["env"]["MALLOC_ARENA_MAX"], "1")
        self.assertEqual(seen["stack"], 1024 * 1024)
        self.assertEqual(seen["env"]["ALUDRA_SOURCE"], "http://127.0.0.1:1/")
        self.assertEqual(
            (seen["env"]["TZ"], seen["env"]["PATH"]), ("Europe/Berlin", "/usr/bin:/bin")
        )
        self.assertEqual(seen["env"]["HOME"], str(self.files_dir))
        self.assertEqual(seen["env"]["TMPDIR"], str(self.files_dir))
        self.assertEqual(Path(seen["cwd"]).resolve(), self.files_dir.resolve())

    def test_service_cannot_be_imported_by_a_plugin(self) -> None:
        seen = self.seen(test=True)
        self.assertTrue(seen["isolated"])
        self.assertEqual(set(seen["modules"].values()), {False}, seen["modules"])

    def test_no_test_variables_outside_test_mode(self) -> None:
        with mock.patch.object(os, "geteuid", return_value=1000):
            seen = self.seen(test=False)
        self.assertEqual([name for name in seen["env"] if name.startswith("ALUDRA_")], [])
        self.assertNotIn("SECRET_TOKEN", seen["env"])

    def started(
        self, test: bool, euid: int, account: Any, slice_unit: str | None = None
    ) -> tuple[mock.Mock, Any, str]:
        """Start ECHO with a stand-in for Popen. Return it, the order it got and the journal."""
        lookup = mock.Mock(side_effect=[account] if account else KeyError(PLUGIN_USER))
        orders: list[Any] = []

        def stopped(*_arguments: Any, **options: Any) -> None:
            options["stdin"].seek(0)
            orders.append(json.load(options["stdin"]))
            raise OSError("stopped by the test")

        popen = mock.Mock(side_effect=stopped)
        journal = io.StringIO()
        with contextlib.ExitStack() as patches:
            patches.enter_context(mock.patch.object(os, "geteuid", return_value=euid))
            patches.enter_context(mock.patch.object(pwd, "getpwnam", lookup))
            patches.enter_context(mock.patch.object(subprocess, "Popen", popen))
            self.chown = patches.enter_context(mock.patch.object(os, "chown"))
            self.mount = patches.enter_context(mock.patch.object(executor_module, "mount_bounded"))
            patches.enter_context(contextlib.redirect_stdout(journal))
            hidden = (Path("/srv/x"),)
            self.executor = Executor(
                test, self.root / "scratch", hidden=hidden, slice_unit=slice_unit
            )
            self.outcome = self.failure(ECHO)
        self.assertEqual(lookup.call_count, 0 if test or euid else 1)
        return popen, orders[0] if orders else None, journal.getvalue()

    def test_root_starts_the_runner_which_confines_itself(self) -> None:
        account = pwd.struct_passwd((PLUGIN_USER, "x", 4242, 4343, "", "/", "/bin/false"))
        popen, order, journal = self.started(test=False, euid=0, account=account)
        options = popen.call_args.kwargs
        self.assertNotIn("user", options, "the runner changes the user itself, after confining")
        self.assertTrue(options["start_new_session"])
        self.assertEqual(popen.call_args.args[0][:3], [sys.executable, "-I", str(RUNNER)])
        directory = popen.call_args.args[0][3]
        self.assertEqual(
            order["confine"],
            {
                "hide": ["/srv/x"],
                "keep": [directory, str(self.files_dir)],
                "write": [str(self.files_dir)],
                "uid": 4242,
                "gid": 4343,
                "handle_fd": options["pass_fds"][1],
            },
        )
        self.assertEqual(order["limits"]["processes"], 512, "the backstop for all data parts")
        self.assertEqual(options["pass_fds"][0], order["broker_fd"])
        self.assertEqual(len(set(options["pass_fds"])), 2, "the broker and the handle")
        self.chown.assert_called_once_with(self.files_dir, 4242, 4343)
        self.mount.assert_called_once_with(self.files_dir, 4242, 4343)
        self.assertEqual(journal, "")

    def test_root_starts_the_runner_in_a_scope_of_its_own(self) -> None:
        account = pwd.struct_passwd((PLUGIN_USER, "x", 4242, 4343, "", "/", "/bin/false"))
        popen, _order, _journal = self.started(False, 0, account, "aludra-plugins.slice")
        command = popen.call_args.args[0]
        directory = command[-1]
        self.assertEqual(
            command,
            [
                "/usr/bin/systemd-run",
                "--scope",
                "--quiet",
                "--collect",
                "--slice=aludra-plugins.slice",
                "--property=TasksMax=32",
                f"--description=Aludra data part {Path(directory).name}",
                "--",
                sys.executable,
                "-I",
                str(RUNNER),
                directory,
            ],
        )
        for test, euid in ((True, 0), (False, 501)):  # not confined: no scope either
            popen, _order, _journal = self.started(test, euid, None, "aludra-plugins.slice")
            self.assertEqual(popen.call_args.args[0][0], sys.executable)

    def test_without_the_plugin_user_nothing_runs(self) -> None:
        popen, _order, journal = self.started(test=False, euid=0, account=None)
        self.assertIn(f"user {PLUGIN_USER} is missing: data parts of plugins do not run", journal)
        self.assertEqual(self.outcome.error, f"the user {PLUGIN_USER} is missing")
        popen.assert_not_called()
        self.chown.assert_not_called()

    def test_no_confinement_in_test_mode_or_without_root(self) -> None:
        for test, euid in ((True, 0), (True, 501), (False, 501)):
            _popen, order, journal = self.started(test, euid, account=None)
            self.assertNotIn("confine", order, (test, euid))
            self.assertNotIn("processes", order["limits"])
            self.assertEqual((self.chown.call_count, journal), (0, ""))
