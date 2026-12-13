"""A delivered file is opened without following a link, and only a regular file is sent.

The data part of a plugin owns its directory of files and may swap a file for a link or a
named pipe at any moment, also after the service looked at it (`open_regular`).
"""

from __future__ import annotations

import os
import threading
import unittest
from pathlib import Path

from service.frame_service.server.http import open_regular
from tests.lib.temp import temp_dir


class OpenRegularTest(unittest.TestCase):
    """What `open_regular` opens and what it refuses."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.secret = self.folder / "secret.json"
        self.secret.write_text('{"password": "x"}')

    def test_regular_file_is_opened(self) -> None:
        picture = self.folder / "picture.jpg"
        picture.write_bytes(b"\xff\xd8\xff")
        with open_regular(picture) as file:
            self.assertEqual(file.read(), b"\xff\xd8\xff")

    def test_link_is_refused(self) -> None:
        link = self.folder / "link.jpg"
        link.symlink_to(self.secret)
        with self.assertRaises(OSError):
            open_regular(link)

    def test_file_swapped_for_a_link_after_a_look_is_refused(self) -> None:
        picture = self.folder / "picture.jpg"
        picture.write_bytes(b"\xff\xd8\xff")
        self.assertTrue(picture.is_file() and not picture.is_symlink(), "the look before")
        picture.unlink()
        picture.symlink_to(self.secret)
        with self.assertRaises(OSError):
            open_regular(picture)

    def test_folder_and_pipe_are_refused_without_waiting(self) -> None:
        folder = self.folder / "folder.jpg"
        folder.mkdir()
        pipe = self.folder / "pipe.jpg"
        os.mkfifo(pipe)
        outcomes: list[str] = []

        def outcome(path: Path) -> str:
            try:
                open_regular(path).close()
            except OSError:
                return "refused"
            return "opened"

        def try_both() -> None:
            outcomes.extend(outcome(path) for path in (folder, pipe))

        opener = threading.Thread(target=try_both, daemon=True)
        opener.start()
        opener.join(timeout=5)
        if opener.is_alive():  # set the waiting opener free, then fail
            with pipe.open("wb"):
                pass
        self.assertEqual(outcomes, ["refused", "refused"])


if __name__ == "__main__":
    unittest.main()
