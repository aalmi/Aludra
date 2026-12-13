"""Many confined data parts at once, as after waking up: none fails for want of processes.

The limit of processes (`RLIMIT_NPROC`) counts per account, threads included, and all data parts
share the one plugin user. With it at 32, eleven data parts with two threads each, the timers of
the kit and two searches came to more than 32, and some failed with "can't start new thread".
The limit of a run is now the scope systemd starts it in (`TasksMax`, on the device). The account
only has a backstop for all of them together. Linux and root, or the tools container.
"""

from __future__ import annotations

import concurrent.futures
import unittest
from unittest import mock

from service.frame_service.plugins import executor as executor_module
from service.frame_service.plugins.executor import Job, Outcome
from service.tests.confinement_support import ConfinedCase, kernel_available
from service.tests.plugin_support import write_plugin
from tests.lib import kernel_route

# A data part as on the device: a few threads (the kit starts a timer for every request) that
# live for a moment at the same time as those of the other data parts.
BUSY = """
    import threading, time

    def work(request):
        threads = [threading.Thread(target=time.sleep, args=(1.5,)) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return len(threads)

    def fetch(request):
        return {"data": {"threads": work(request)}}

    def search(request):
        return {"results": [{"value": str(work(request)), "label": "found"}]}
"""
FETCHES, SEARCHES = 12, 2
# An account of its own: the limit counts per account, and other containers on the same machine
# may run processes as nobody.
ACCOUNT = mock.Mock(pw_uid=47_013, pw_gid=47_013)
OLD_LIMIT = 32


class Kernel(ConfinedCase):
    """All data parts at once, confined as the plugin user."""

    def run_all(self) -> list[Outcome]:
        executor = self.executor(ACCOUNT)
        jobs = []
        for number in range(FETCHES + SEARCHES):
            name = f"busy{number}"
            directory = write_plugin(self.root / "srv/plugins", name, BUSY)
            function = "fetch" if number < FETCHES else "search"
            files = self.root / "run/frame/plugin-files" / name
            jobs.append(Job(directory, function, {"query": "x"}, (), files))
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            return list(pool.map(executor.run, jobs))

    def test_all_data_parts_and_two_searches_at_once(self) -> None:
        outcomes = self.run_all()
        failed = [outcome.error for outcome in outcomes if outcome.result is None]
        self.assertEqual(failed, [])

    def test_with_one_limit_of_32_for_the_account_some_fail(self) -> None:
        with mock.patch.object(executor_module, "ACCOUNT_PROCESS_LIMIT", OLD_LIMIT):
            outcomes = self.run_all()
        failed = [outcome.error for outcome in outcomes if outcome.result is None]
        self.assertTrue(failed, "the counter-proof proves nothing")
        self.assertTrue(any("can't start new thread" in error for error in failed), failed)

    def test_a_run_in_a_scope_is_confined_all_the_same(self) -> None:
        # A stand-in for systemd-run (no systemd here): notes its arguments and becomes the
        # command after `--`, as `systemd-run --scope` does once the scope is there.
        noted = self.root / "scope-arguments"
        program = self.root / "systemd-run"
        script = f'#!/bin/sh\nprintf "%s\\n" "$@" > {noted}\n'
        script += 'while [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n'
        program.write_text(script, encoding="utf-8")
        program.chmod(0o755)
        executor = self.executor(ACCOUNT, slice_unit="aludra-plugins.slice")
        with mock.patch.object(executor_module, "SYSTEMD_RUN", str(program)):
            outcome = executor.run(self.job("scoped", BUSY))
        self.assertEqual(outcome.result, {"data": {"threads": 3}}, outcome.error)
        arguments = noted.read_text(encoding="utf-8").splitlines()
        self.assertIn("--property=TasksMax=32", arguments)
        self.assertIn("--slice=aludra-plugins.slice", arguments)


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to make namespaces."""

    def test_kernel_tests_pass_in_the_container(self) -> None:
        names = [name for name in dir(Kernel) if name.startswith("test_")]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the kernel tests either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(loader, (), Kernel, InContainer, kernel_available())
