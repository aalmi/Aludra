"""The example photos of the display's mock are drawn once and kept (display/tests/mock_photos.py).

Drawing one takes seconds. Every test job of the display has a mock of its own, and on a busy
machine a job that drew its photos itself got them later than the display waits for a photo.
"""

from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from display.tests import mock_photos
from tests.lib.temp import temp_dir

# The picture itself, without what this process remembers of it.
picture = mock_photos.picture.__wrapped__


class KeptPhotosTest(unittest.TestCase):
    """A picture is drawn by the first process that asks for it and read by the others."""

    def setUp(self) -> None:
        self.kept = temp_dir(self) / "mock-photos"
        patched = mock.patch.object(mock_photos, "KEPT", self.kept)
        patched.start()
        self.addCleanup(patched.stop)

    def test_a_picture_is_drawn_once_and_read_after(self) -> None:
        drawn = picture(1, "thumb")
        self.assertTrue(drawn.startswith(b"\x89PNG"))
        self.assertEqual([path.name for path in self.kept.iterdir()], [self.name_of(1, "thumb")])
        with mock.patch.object(mock_photos, "draw", side_effect=AssertionError("drawn again")):
            self.assertEqual(picture(1, "thumb"), drawn)
            # The scenes repeat. An unknown size is the full one.
            self.assertEqual(picture(1 + len(mock_photos.SCENES), "thumb"), drawn)

    def test_pictures_of_another_way_of_drawing_go(self) -> None:
        self.kept.mkdir()
        old = self.kept / "000000000000-1-240.png"
        old.write_bytes(b"old")
        unfinished = self.kept / f"{self.name_of(2, 'thumb')}.123.part"
        unfinished.write_bytes(b"half")
        drawn = picture(1, "thumb")
        self.assertFalse(old.exists())
        self.assertEqual((self.kept / self.name_of(1, "thumb")).read_bytes(), drawn)
        self.assertNotEqual(picture(2, "thumb"), b"half", "a file not finished is no picture")

    def test_without_a_place_to_keep_them_every_process_draws(self) -> None:
        blocked = temp_dir(self) / "file"
        blocked.write_bytes(b"")
        with mock.patch.object(mock_photos, "KEPT", blocked / "mock-photos"):
            self.assertTrue(picture(1, "thumb").startswith(b"\x89PNG"))

    def test_all_are_drawn_ahead_of_the_jobs(self) -> None:
        # Small ones, drawn in this process: one of its own would not know the changes made here.
        small = mock.patch.object(mock_photos, "SIZES", {"full": 48, "thumb": 24})
        here = mock.patch.object(mock_photos, "ProcessPoolExecutor", ThreadPoolExecutor)
        with small, here:
            mock_photos.draw_all(2)
            names = sorted(path.name for path in self.kept.iterdir())
            scenes = range(len(mock_photos.SCENES))
            wanted = sorted(
                self.name_of(index, size) for index in scenes for size in ("full", "thumb")
            )
            self.assertEqual(names, wanted)
        with (
            small,
            mock.patch.object(mock_photos, "ProcessPoolExecutor", side_effect=AssertionError),
        ):
            mock_photos.draw_all(2)

    @staticmethod
    def name_of(index: int, size: str) -> str:
        return Path(mock_photos.kept_file(index, size)).name


if __name__ == "__main__":
    unittest.main()
