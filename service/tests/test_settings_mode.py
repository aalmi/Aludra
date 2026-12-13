"""settings.json readable for root only from the start on, also on a device of an older version.

Older images and the migration of an existing device (docs/updates.md) left the file 0644.
The service closes it when it starts, and opens the write-protected system for that only then.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.settings import SettingsStore
from service.frame_service.write_window import WriteWindow
from service.tests.system_samples import DEFAULTS
from tests.lib.temp import temp_dir


class CountingWindow(WriteWindow):
    """A window on a writable system that counts how often it is opened."""

    def __init__(self) -> None:
        """Create the window. Nothing is opened yet."""
        super().__init__(active=False)
        self.opened = 0

    def __enter__(self) -> WriteWindow:
        """Count the opening."""
        self.opened += 1
        return super().__enter__()


def mode_of(path: Path) -> int:
    """Return the permission bits of a file."""
    return stat.S_IMODE(path.stat().st_mode)


class CloseModeTest(unittest.TestCase):
    """The store gives an older file its mode, and writes nothing else."""

    def setUp(self) -> None:
        self.file = temp_dir(self) / "etc" / "settings.json"
        self.file.parent.mkdir()
        self.window = CountingWindow()
        self.store = SettingsStore(self.file, self.window, DEFAULTS)

    def test_an_open_file_is_closed(self) -> None:
        self.file.write_text('{"core": {"interval_s": 30}}', encoding="utf-8")
        self.file.chmod(0o644)
        content = self.file.read_bytes()
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.store.close_mode()
        self.assertEqual(mode_of(self.file), 0o600)
        self.assertEqual(self.window.opened, 1)
        self.assertEqual(self.file.read_bytes(), content, "the content stays as it was")
        self.assertIn("settings.json was readable for others", said.getvalue())

    def test_a_second_name_of_the_file_keeps_its_mode(self) -> None:
        """After a migration the file is a hard link to the one of the old state."""
        old = self.file.parent / "old-settings.json"
        old.write_text('{"core": {"interval_s": 30}}', encoding="utf-8")
        old.chmod(0o644)
        os.link(old, self.file)
        before = old.stat()
        with contextlib.redirect_stdout(io.StringIO()):
            self.store.close_mode()
        self.assertEqual(mode_of(self.file), 0o600)
        after = old.stat()
        self.assertEqual(
            (mode_of(old), after.st_ino, after.st_mtime_ns, after.st_nlink),
            (0o644, before.st_ino, before.st_mtime_ns, 1),
            "the file of the old state is not touched",
        )
        self.assertEqual(self.file.read_bytes(), old.read_bytes())
        self.assertEqual(list(self.file.parent.glob(".*")), [], "no temporary file is left")

    def test_a_closed_file_or_none_needs_no_window(self) -> None:
        self.store.close_mode()
        self.file.write_text("{}", encoding="utf-8")
        for mode in (0o600, 0o400):
            self.file.chmod(mode)
            self.store.close_mode()
            self.assertEqual(mode_of(self.file), mode)
        self.assertEqual(self.window.opened, 0)

    def test_a_link_is_not_followed(self) -> None:
        elsewhere = self.file.parent / "elsewhere"
        elsewhere.write_text("{}", encoding="utf-8")
        elsewhere.chmod(0o644)
        self.file.symlink_to(elsewhere)
        self.store.close_mode()
        self.assertEqual((mode_of(elsewhere), self.window.opened), (0o644, 0))


class StartTest(unittest.TestCase):
    """The service closes the file at its start, before anything changes a setting."""

    def test_start_closes_settings_json(self) -> None:
        root = temp_dir(self)
        # Where an older version left it: moved onto the data area first, its mode with it.
        old = root / "etc" / "settings.json"
        old.parent.mkdir()
        old.write_text(json.dumps({"core": {"interval_s": 30}}), encoding="utf-8")
        old.chmod(0o644)
        settings = root / "data/configuration/settings.json"
        environment = mock.patch.dict(os.environ, {"ALUDRA_TEST": str(root)})
        with environment, contextlib.redirect_stdout(io.StringIO()):
            app = App(Paths.from_environment())
            no_loops = mock.patch.object(app.supervisor, "start")
            with no_loops, mock.patch.object(app.plugins, "start"):
                app.start()
        self.assertEqual(mode_of(settings), 0o600)
        self.assertFalse(old.exists())
        self.assertEqual(app.settings.core()["interval_s"], 30)
