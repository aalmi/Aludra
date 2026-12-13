"""Helpers of the runner tests: sources of tiny plugins and the base of the test classes."""

from __future__ import annotations

import os
import time
import unittest
from pathlib import Path
from typing import Any

from service.frame_service.plugins.executor import ERROR_MAX, Executor, Job, Outcome
from service.tests.plugin_support import expect_no_runner_left, write_plugin
from tests.lib.temp import temp_dir

ECHO = "def fetch(request):\n    return {'data': {'got': request}}\n"
HANG_WITH_CHILD = """
    import os, pathlib, subprocess, time

    def fetch(request):
        child = subprocess.Popen(["sleep", "300"])
        pathlib.Path("pids").write_text(f"{os.getpid()} {child.pid}")
        if request.get("hang"):
            time.sleep(300)
        return {"data": {}}
"""
OPEN_URL = """
    import socket, urllib.request

    def fetch(request):
        if "address" in request:
            socket.socket().connect((request["address"], 80))
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request["url"], timeout=5) as answer:
            return {"data": {"body": answer.read().decode()}}
"""
SURROUNDINGS = """
    import os, sys, threading

    def importable(name):
        try:
            __import__(name)
        except ImportError:
            return False
        return True

    def fetch(request):
        names = ("frame_service", "service.frame_service", "plugin_runner", "sneaky", "tests")
        modules = {name: importable(name) for name in names}
        isolated = bool(sys.flags.isolated)
        data = {"env": dict(os.environ), "cwd": os.getcwd(), "modules": modules}
        return {"data": {**data, "isolated": isolated, "stack": threading.stack_size()}}
"""


def alive(pid: int) -> bool:
    """Tell whether a process with this number runs (a zombie has ended and does not count)."""
    if Path("/proc/self/stat").exists():
        # A zombie only waits for its parent to collect it. Where nothing collects (the first
        # process of a CI container), signal 0 would still find it.
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        except (FileNotFoundError, ProcessLookupError):
            return False  # ended, or ended while it was read
        return stat.rpartition(")")[2].split()[0] != "Z"
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # it exists and belongs to someone else
    return True


class RunnerCase(unittest.TestCase):
    """Base: writes a plugin into a temporary directory and runs it through an executor."""

    def setUp(self) -> None:
        """Create the directories and an executor in test mode."""
        self.root = temp_dir(self)
        expect_no_runner_left(self, self.root)
        self.files_dir = self.root / "files"
        self.executor = Executor(test=True, scratch=self.root / "scratch", time_limit_s=20)

    def run_plugin(
        self, source: str, request: dict[str, Any] | None = None, **more: Any
    ) -> Outcome:
        """Write the plugin (`more`: function, network, parts of plugin.json) and run it."""
        function, network = more.pop("function", "fetch"), more.pop("network", ())
        directory = write_plugin(
            self.root / f"plugins{time.monotonic_ns()}", "probe", source, **more
        )
        return self.executor.run(Job(directory, function, request or {}, network, self.files_dir))

    def failure(self, source: str, request: dict[str, Any] | None = None, **more: Any) -> Outcome:
        """Run a plugin that has to fail and return the outcome."""
        outcome = self.run_plugin(source, request, **more)
        self.assertIsNone(outcome.result)
        self.assertTrue(outcome.error)
        self.assertLessEqual(len(outcome.error), ERROR_MAX)
        return outcome
