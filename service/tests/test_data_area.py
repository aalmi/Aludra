"""Settings and secrets move from /etc/aludra onto the data area: once, whole, without loss."""

from __future__ import annotations

import contextlib
import io
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any, Callable
from unittest import mock

from service.frame_service import data_area, files
from service.frame_service.paths import Paths
from service.frame_service.write_window import WriteWindow
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

# What an older version left in /etc/aludra: its two files, one of the first version, and the
# hidden file of a write a power cut ended.
OLD = {
    "settings.json": (b'{"core": {"interval_s": 30}}', 0o600),
    "secrets.json": (b'{"wifi": [{"ssid": "Testnetz", "password": "geheim1234"}]}', 0o600),
    "einstellungen.txt": (b"dauer=15\n", 0o644),
    ".settings.json.12-34.new": (b'{"co', 0o644),
}


class CountingWindow(WriteWindow):
    """A write window that counts how often it was opened."""

    def __init__(self) -> None:
        super().__init__(active=False)
        self.opened = 0

    def __enter__(self) -> WriteWindow:
        """Count the opening, then open as a window does."""
        self.opened += 1
        return super().__enter__()


class CutError(OSError):
    """The power went off here."""


class AreaCase(unittest.TestCase):
    """A device below a test directory, its settings still in the old place."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.root)}):
            self.paths = Paths.from_environment()
        self.window = CountingWindow()

    def old_device(self) -> None:
        self.paths.old_configuration.mkdir()
        for name, (content, mode) in OLD.items():
            path = self.paths.old_configuration / name
            path.write_bytes(content)
            path.chmod(mode)

    def migrate(self) -> list[str]:
        with contextlib.redirect_stdout(io.StringIO()):
            return data_area.migrate(self.paths, self.window)

    def moved(self) -> dict[str, tuple[bytes, int]]:
        found = {}
        for path in sorted(self.paths.configuration.iterdir()):
            found[path.name] = (path.read_bytes(), stat.S_IMODE(path.stat().st_mode))
        return found


class FreshDeviceTest(AreaCase):
    """Nothing in the old place."""

    def test_the_folder_is_made_once_for_root_alone(self) -> None:
        self.assertEqual(self.migrate(), [])
        mode = stat.S_IMODE(self.paths.configuration.stat().st_mode)
        self.assertEqual(mode, data_area.FOLDER_MODE)
        self.assertEqual(self.window.opened, 1)
        self.assertEqual(self.migrate(), [])
        self.assertEqual(self.window.opened, 1, "a second run opens nothing")

    def test_an_empty_old_folder_is_no_work(self) -> None:
        self.paths.configuration.mkdir(parents=True)
        self.paths.old_configuration.mkdir()
        self.assertEqual(self.migrate(), [])
        self.assertEqual(self.window.opened, 0)

    def test_what_is_no_file_stays_where_it_is(self) -> None:
        self.paths.configuration.mkdir(parents=True)
        self.paths.old_configuration.mkdir()
        (self.paths.old_configuration / "folder").mkdir()
        (self.paths.old_configuration / "link").symlink_to("/nonexistent")
        self.assertEqual(self.migrate(), [])
        self.assertEqual(self.moved(), {})


class MigratedDeviceTest(AreaCase):
    """A device of an older version: everything moves, content and mode as they were."""

    def test_everything_moves(self) -> None:
        self.old_device()
        report = self.migrate()
        self.assertEqual(self.moved(), OLD)
        self.assertEqual(list(self.paths.old_configuration.iterdir()), [])
        self.assertEqual(sorted(report), sorted(f"{name} moved" for name in OLD))
        self.assertEqual(self.window.opened, 1)

    def test_a_second_run_does_nothing(self) -> None:
        self.old_device()
        self.migrate()
        before = self.moved()
        self.assertEqual(self.migrate(), [])
        self.assertEqual((self.moved(), self.window.opened), (before, 1))

    def test_the_service_finds_its_settings_afterwards(self) -> None:
        self.old_device()
        self.migrate()
        self.assertEqual(files.read_json_object(self.paths.settings_file)["core"]["interval_s"], 30)
        wifi = files.read_json_object(self.paths.secrets_file)["wifi"]
        self.assertEqual(wifi[0]["ssid"], "Testnetz")

    def test_a_file_unlike_the_one_on_the_data_area_is_kept_beside_it(self) -> None:
        self.old_device()
        self.paths.configuration.mkdir(parents=True)
        self.paths.settings_file.write_bytes(b'{"core": {"interval_s": 12}}')
        report = self.migrate()
        self.assertEqual(self.paths.settings_file.read_bytes(), b'{"core": {"interval_s": 12}}')
        [kept] = self.paths.configuration.glob("settings.json.old-*")
        self.assertEqual(kept.read_bytes(), OLD["settings.json"][0])
        self.assertIn(
            f"settings.json differs from the one on the data area, kept as {kept.name}", report
        )
        self.assertFalse((self.paths.old_configuration / "settings.json").exists())


class InterruptedTest(AreaCase):
    """A power cut before any single step: the next run ends with everything moved, once."""

    def cut_after(self, steps: int) -> Callable[..., Any]:
        """Return a stand-in for a step that lets `steps` steps through and then cuts."""
        done = [0]

        def step(original: Callable[..., Any]) -> Callable[..., Any]:
            def cut(*arguments: Any, **named: Any) -> Any:
                if done[0] >= steps:
                    raise CutError("power cut")
                done[0] += 1
                return original(*arguments, **named)

            return cut

        return step

    def run_cut(self, steps: int) -> bool:
        """Move with a cut after `steps` steps (copies and removals). Tell whether it finished."""
        step = self.cut_after(steps)
        writes = mock.patch.object(files, "write_atomic", step(files.write_atomic))
        removals = mock.patch.object(Path, "unlink", step(Path.unlink))
        with writes, removals:
            try:
                self.migrate()
            except CutError:
                return False
        return True

    def test_cut_before_every_step(self) -> None:
        for steps in range(2 * len(OLD) + 2):
            with self.subTest(steps=steps):
                self.setUp()
                self.old_device()
                finished = self.run_cut(steps)
                self.migrate()  # the next start
                self.assertEqual(self.moved(), OLD)
                self.assertEqual(list(self.paths.old_configuration.iterdir()), [])
                self.assertEqual(self.migrate(), [])
            if finished:
                return  # every cut before the last step was tried
        self.fail("the move took more steps than a copy and a removal per file")

    def test_a_failure_at_the_start_of_the_service_ends_it_after_a_pause(self) -> None:
        self.old_device()
        broken = mock.patch.object(data_area, "_move", side_effect=OSError("disk"))
        paused = mock.patch("service.frame_service.data_area.time.sleep")
        output = io.StringIO()
        failed = self.assertRaises(OSError)
        with broken, paused as sleep, contextlib.redirect_stdout(output), failed:
            data_area.run_at_start(self.paths, self.window)
        sleep.assert_called_once_with(data_area.RETRY_PAUSE_S)
        self.assertIn("could not be moved (disk)", output.getvalue())
        self.assertEqual(len(list(self.paths.old_configuration.iterdir())), len(OLD))


class CommandTest(AreaCase):
    """`python3 -m frame_service.data_area`, as aludra-data.service runs it."""

    def test_moves_and_ends_with_success(self) -> None:
        self.old_device()
        environment = {**os.environ, "PYTHONPATH": str(REPO / "service")}
        environment["ALUDRA_TEST"] = str(self.root)
        command = [sys.executable, "-B", "-m", "frame_service.data_area"]
        done = subprocess.run(command, capture_output=True, text=True, env=environment, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.moved(), OLD)


if __name__ == "__main__":
    unittest.main()
