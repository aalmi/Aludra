"""An upload opens the write window for its writes only, not for its conversions."""

from __future__ import annotations

import io
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.api_v2 import photo_upload
from service.frame_service.photos.outcome import Shrunk
from service.frame_service.photos.upload_room import UploadRoom
from service.frame_service.write_window import WriteWindow
from service.tests import photo_samples as samples
from tests.lib import fixtures
from tests.lib.temp import temp_dir


def open_writers(window: WriteWindow) -> int:
    """Return how many writers are inside the window right now."""
    return window._open_count


class UploadWindowTest(unittest.TestCase):
    """The window is left while ffmpeg runs (up to minutes per picture)."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        fixtures.write_data_dir(self.root, photos=1)
        self.store = samples.photo_store(self.root)
        self.window = self.store._window
        self.photo = fixtures.photo_cache() / "bild1.jpg"

    def test_the_conversions_run_outside_the_window(self) -> None:
        seen: list[int] = []
        shrink = self.store.converter.shrink

        def recording(*arguments: Any, **options: Any) -> Shrunk:
            seen.append(open_writers(self.window))
            return shrink(*arguments, **options)

        received = self.root / "received.jpg"
        received.write_bytes(self.photo.read_bytes())
        with mock.patch.object(self.store.converter, "shrink", recording):
            name = self.store.store_upload(received, "a.jpg")
        self.assertIsNotNone(name)
        self.assertEqual(seen, [0, 0], "photo and thumbnail, both outside the window")
        self.assertTrue((self.root / "data" / "thumbs" / str(name)).is_file())

    def test_a_refused_upload_leaves_nothing_behind(self) -> None:
        received = self.root / "received.jpg"
        received.write_bytes(b"#EXTM3U\n")
        self.assertIsNone(self.store.store_upload(received, "a.jpg"))
        self.assertEqual(list((self.root / "data" / "photos").glob("*")), [])
        self.assertEqual(list((self.root / "data" / "meta").glob("*")), [])

    def test_the_body_is_received_in_the_window_and_stored_outside_it(self) -> None:
        body = self.photo.read_bytes()
        seen: list[int] = []
        app = mock.Mock(window=self.window, paths=self.store._paths)
        app.photos.upload_room = UploadRoom(lambda: 10**12, free_min_bytes=0)

        def store_upload(received: Path, *_: object) -> str:
            seen.append(open_writers(self.window))
            self.assertEqual(received.read_bytes(), body)
            return "stored.jpg"

        app.photos.store_upload = store_upload
        request = mock.Mock(app=app, rfile=io.BytesIO(body))
        request.content_length.return_value = len(body)
        self.assertEqual(photo_upload.receive(request, "a.jpg"), "stored.jpg")
        self.assertEqual(seen, [0])
        self.assertEqual(list(self.store._paths.incoming.glob("*")), [], "the body is removed")
