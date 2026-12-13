"""The address space of a data part (256 MB) under the limits the device applies.

On the tablet the news once failed with "can't start new thread": the threads of the kit with
the stacks of the system and the arenas glibc gives every thread had used up the 256 MB. macOS
applies no limit of address space and has no `/proc/self/status`, so these tests need Linux:
here, or in the tools container (`kernel_route`, no root needed). Each test that shows an
effect has its counter-proof: with the limits as they were, the same run fails.
"""

from __future__ import annotations

import contextlib
import http.server
import io
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.plugins import executor as executor_module
from service.frame_service.plugins.executor import MEMORY_LIMIT_BYTES, USAGE_VARIABLE
from service.tests.runner_support import RunnerCase
from tests.lib import kernel_route
from tests.lib.paths import REPO
from tests.lib.stack import ServiceStack
from tests.lib.waiting import wait_until

# A share of the limit that leaves room for answers larger than those of the tests.
SHARE_MAX = 0.6
WORKERS = 8  # each with a request of the kit, which starts a timer thread of its own
SYSTEM_STACK_BYTES = 8 * 2**20
# Threads that each fetch through the kit at the same time and keep some memory.
THREADS = """
    import threading
    from frame_kit import net

    def fetch(request):
        errors, kept = [], []

        def work():
            try:
                body = net.get_bytes(request["url"], timeout_s=10)
                kept.append([bytes(2000) for _ in range(300)] + [body])
            except Exception as error:
                errors.append(repr(error))

        threads = [threading.Thread(target=work) for _ in range(request["workers"])]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return {"data": {"fetched": len(kept), "errors": errors[:2]}}
"""
USAGE_LINE = "plugin {id}: fetch took "


class _Slow(http.server.BaseHTTPRequestHandler):
    """Answers after a second, so that every worker and its timer live at the same time."""

    def do_GET(self) -> None:
        time.sleep(1)
        self.send_response(200)
        self.send_header("Content-Length", "5")
        self.end_headers()
        self.wfile.write(b"hello")

    def log_message(self, format: str, *arguments: Any) -> None:  # noqa: A002 - base class
        del format, arguments


class AddressSpace(RunnerCase):
    """What fits into the address space of one data part."""

    def slow_source(self) -> str:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Slow)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}/"

    def run_threads(self) -> Any:
        return self.run_plugin(THREADS, {"url": self.slow_source(), "workers": WORKERS})

    def test_memory_over_the_limit_cannot_be_allocated(self) -> None:
        source = "def fetch(request):\n    return {'data': {'n': len(bytearray(600 * 2**20))}}\n"
        self.assertIn("MemoryError", self.failure(source).error)

    def test_threads_with_requests_of_the_kit_fit_with_room_to_spare(self) -> None:
        outcome = self.run_threads()
        self.assertEqual(outcome.result, {"data": {"fetched": WORKERS, "errors": []}})
        self.assertGreaterEqual(outcome.usage["threads_max"], 2 * WORKERS + 1)
        self.assertLess(outcome.usage["peak_bytes"], SHARE_MAX * MEMORY_LIMIT_BYTES)

    def test_with_the_stacks_and_arenas_of_the_system_they_do_not_fit(self) -> None:
        stacks = mock.patch.object(executor_module, "THREAD_STACK_BYTES", SYSTEM_STACK_BYTES)
        journal = io.StringIO()
        arenas = mock.patch.object(executor_module, "MALLOC_ARENAS", "")
        with stacks, arenas, contextlib.redirect_stdout(journal):
            outcome = self.run_threads()
        # Whether the thread of a worker or the timer of its request is the first that does not
        # fit decides by timing: the run fails, or a worker reports the error and fetches nothing.
        if outcome.result is not None:
            self.assertLess(outcome.result["data"]["fetched"], WORKERS)
        reported = outcome.error or json.dumps(outcome.result)
        self.assertIn("can't start new thread", reported, "the counter-proof proves nothing")
        # Near the limit, a run is named in the journal (on the device as well).
        self.assertIn("plugin probe: fetch took", journal.getvalue())
        self.assertIn(" of 256 MB", journal.getvalue())
        # The next stack did not fit: less room was left than one stack. How close the peak
        # came beyond that depends on the mappings of the system (98% on Ubuntu 24.04).
        self.assertLess(MEMORY_LIMIT_BYTES - outcome.usage["peak_bytes"], SYSTEM_STACK_BYTES)


def bundled_with_data_parts() -> list[str]:
    """Return the bundled plugins that have a data part."""
    return sorted(path.parent.name for path in (REPO / "plugins").glob("*/source.py"))


def switch_all_on(data_dir: Path) -> None:
    """Switch on every bundled plugin with a data part, the settings of the tests kept."""
    path = data_dir / "data/configuration/settings.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    for name in bundled_with_data_parts():
        document["plugins"][name] = {**document["plugins"].get(name, {}), "enabled": True}
    path.write_text(json.dumps(document), encoding="utf-8")


class BundledDataParts(unittest.TestCase):
    """Every bundled data part, run by the service against the stand-ins of its sources."""

    def test_each_stays_well_below_the_limit(self) -> None:
        stack = ServiceStack(environment={USAGE_VARIABLE: "1"}, prepare=switch_all_on)
        self.addCleanup(stack.close)
        catalog = {plugin["id"] for plugin in stack.client.state()["plugins"]}
        expected = sorted(set(bundled_with_data_parts()) & catalog)
        self.assertGreater(len(expected), 8)

        def lines() -> dict[str, str]:
            found = {}
            for line in stack.log().splitlines():
                for name in expected:
                    if USAGE_LINE.format(id=name) in line:
                        found[name] = line
            return found

        wait_until(lambda: len(lines()) == len(expected), timeout=60)
        seen = lines()
        self.assertEqual(sorted(seen), expected, stack.log()[-3000:])
        for name, line in seen.items():
            with self.subTest(plugin=name):
                share = int(line.split("(")[1].split("%")[0]) / 100
                self.assertLessEqual(share, SHARE_MAX, line)


class InContainer(unittest.TestCase):
    """Runs this module in the tools container, where Linux applies the limits."""

    def test_limits_hold_in_the_container(self) -> None:
        names = [name for case in (AddressSpace, BundledDataParts) for name in dir(case)]
        tests = [name for name in names if name.startswith("test_")]
        kernel_route.run_in_container(self, __name__, tests, namespaces=False)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the tests right here on Linux, or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    kernels = (AddressSpace, BundledDataParts)
    return kernel_route.suite(loader, (), kernels, InContainer, sys.platform == "linux")
