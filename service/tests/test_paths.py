"""Paths of the device: what a confined data part does not see."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service.paths import Paths


class HiddenFromPlugins(unittest.TestCase):
    """The cover of a confined data part lies over every place the device keeps its files."""

    def setUp(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            self.paths = Paths.from_environment()

    def test_settings_photos_card_runtime_files_and_tmp_are_covered(self) -> None:
        settings = "/srv/aludra/configuration"
        device = (settings, "/srv/aludra", "/media/card", "/run/aludra", "/tmp")  # noqa: S108
        # Where the settings lay before the data area held them.
        old = ("/etc/aludra",)
        # The sockets, shared memory, message queues and temporary files of the system.
        shared = ("/run", "/dev/shm", "/dev/mqueue", "/var/tmp")  # noqa: S108
        expected = tuple(Path(path) for path in (*device, *old, *shared))
        self.assertEqual(self.paths.hidden_from_plugins, expected)

    def test_the_files_of_all_plugins_lie_below_a_covered_directory(self) -> None:
        own = (self.paths.plugin_files, self.paths.plugin_kept, self.paths.user_plugins)
        for files in (*own, self.paths.settings_file, self.paths.secrets_file):
            with self.subTest(files=files):
                self.assertTrue(
                    any(files.is_relative_to(hidden) for hidden in self.paths.hidden_from_plugins)
                )


if __name__ == "__main__":
    unittest.main()
