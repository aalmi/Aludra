"""The Safari check of the page picks its files and its iPhone (remote/tools/safari_check.py).

Safari itself runs only on macOS and outside ./check. These tests cover what decides what runs.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

from remote.tests import job
from remote.tools import safari_check, simulator_shots
from tests.lib.fixtures import MissingToolError


class FilesTest(unittest.TestCase):
    """Which test files run in Safari, and in which variants."""

    def test_only_files_that_declare_safari_run(self) -> None:
        names = [path.name for path in safari_check.safari_files()]
        self.assertIn("smoke.test.mjs", names)
        self.assertNotIn("general.test.mjs", names)
        for path in safari_check.safari_files():
            self.assertIn("safari", path.read_text(encoding="utf-8").splitlines()[0])

    def test_safari_runs_its_own_variants_and_both_layouts(self) -> None:
        smoke = next(p for p in safari_check.safari_files() if p.name == "smoke.test.mjs")
        self.assertEqual(safari_check.variants(smoke), ["phone", "desktop"])

    def test_the_pictures_get_photos_in_the_device(self) -> None:
        header = simulator_shots.SCRIPT.read_text(encoding="utf-8")
        self.assertTrue(header.startswith("// photos: "))


class DeviceTest(unittest.TestCase):
    """The iPhone is found by its name, with the newest iOS that has it (by number)."""

    LISTED: ClassVar[dict[str, object]] = {
        "devices": {
            "com.apple.CoreSimulator.SimRuntime.iOS-9-3": [
                {"name": "iPhone 17", "udid": "OLD", "state": "Shutdown"}
            ],
            "com.apple.CoreSimulator.SimRuntime.iOS-26-2": [
                {"name": "iPhone 17", "udid": "NEW", "state": "Booted"},
                {"name": "iPad Air", "udid": "PAD", "state": "Shutdown"},
            ],
            "com.apple.CoreSimulator.SimRuntime.watchOS-11-0": [
                {"name": "iPhone 17", "udid": "WATCH", "state": "Shutdown"}
            ],
        }
    }

    def find(self, name: str) -> dict[str, str]:
        with mock.patch.object(simulator_shots, "simctl", return_value=json.dumps(self.LISTED)):
            return simulator_shots.find_device(name)

    def test_the_newest_ios_wins(self) -> None:
        self.assertEqual(self.find("iPhone 17")["udid"], "NEW")

    def test_an_unknown_name_says_how_to_list_them(self) -> None:
        with self.assertRaisesRegex(MissingToolError, "simctl list devices"):
            self.find("iPhone 3G")


class NothingRanTest(unittest.TestCase):
    """The check passes only when something ran, and a file that hangs does not stop it."""

    def main(self, *arguments: str) -> tuple[int, str]:
        printed = io.StringIO()
        with (
            mock.patch("sys.argv", ["safari_check", *arguments]),
            contextlib.redirect_stdout(printed),
        ):
            try:
                return safari_check.main(), printed.getvalue()
            except SystemExit as stopped:
                return int(stopped.code or 0), printed.getvalue()

    def test_without_safari_files_the_mac_check_fails(self) -> None:
        with mock.patch.object(safari_check, "safari_files", return_value=[]):
            code, printed = self.main("--no-simulator")
        self.assertEqual(code, 1)
        self.assertNotIn("all checks passed", printed)

    def test_leaving_out_both_is_refused(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            code, printed = self.main("--no-mac", "--no-simulator")
        self.assertNotEqual(code, 0)
        self.assertNotIn("all checks passed", printed)

    def test_a_file_that_hangs_fails_after_its_time(self) -> None:
        hung = subprocess.TimeoutExpired(["node"], safari_check.FILE_TIMEOUT_S, output="ok   x\n")
        stack = mock.MagicMock()
        with (
            mock.patch.object(job, "service_for", return_value=stack),
            mock.patch.object(safari_check, "SafariDriver", return_value=mock.MagicMock()),
            mock.patch.object(job, "test_environment", return_value={}),
            mock.patch.object(subprocess, "run", side_effect=hung) as run,
            contextlib.redirect_stdout(io.StringIO()) as printed,
        ):
            passed = safari_check.run_file(Path("smoke.test.mjs"), "phone")
        self.assertFalse(passed)
        self.assertEqual(run.call_args.kwargs["timeout"], safari_check.FILE_TIMEOUT_S)
        self.assertIn("did not end", printed.getvalue())


class BootTest(unittest.TestCase):
    """An iPhone booted for the check is shut down again, also when a later step fails."""

    def test_a_failure_after_the_boot_shuts_the_iphone_down(self) -> None:
        calls: list[str] = []

        def simctl(*arguments: str) -> str:
            calls.append(arguments[0])
            if arguments[0] == "bootstatus":
                raise RuntimeError("simctl bootstatus failed")
            return ""

        device = {"udid": "NEW", "name": "iPhone 17", "state": "Shutdown", "runtime": "iOS-26-2"}
        with (
            mock.patch.object(simulator_shots, "find_device", return_value=device),
            mock.patch.object(simulator_shots, "simctl", side_effect=simctl),
            self.assertRaises(RuntimeError),
        ):
            simulator_shots.Simulator()
        self.assertEqual(calls, ["boot", "bootstatus", "shutdown"])

    def test_one_that_was_on_already_stays_on(self) -> None:
        device = {"udid": "NEW", "name": "iPhone 17", "state": "Booted", "runtime": "iOS-26-2"}
        with (
            mock.patch.object(simulator_shots, "find_device", return_value=device),
            mock.patch.object(simulator_shots, "simctl", side_effect=RuntimeError("no")) as simctl,
            self.assertRaises(RuntimeError),
        ):
            simulator_shots.Simulator()
        self.assertNotIn("shutdown", [call.args[0] for call in simctl.call_args_list])


if __name__ == "__main__":
    unittest.main()
