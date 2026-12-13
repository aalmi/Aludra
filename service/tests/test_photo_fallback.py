"""When no shrunk copy can be made: failures are remembered, only small originals go out."""

from __future__ import annotations

import contextlib
import io
import subprocess
import time
from pathlib import Path
from unittest import mock

from service.frame_service import files
from service.frame_service.photos import cache as photo_cache
from service.frame_service.photos import images
from service.frame_service.photos import store as photo_store
from service.frame_service.photos.library import CARD
from service.frame_service.photos.outcome import Shrunk
from service.tests import photo_samples as samples
from service.tests.test_photo_cache import StoreCase


class FallbackTest(StoreCase):
    """A copy the converter cannot make: tried once, and an original only below the limits."""

    def setUp(self) -> None:
        super().setUp()
        self.journal = io.StringIO()
        stack = contextlib.ExitStack()
        stack.enter_context(contextlib.redirect_stdout(self.journal))
        self.addCleanup(stack.close)

    def card_file(self, name: str, content: bytes) -> Path:
        """Write a file onto the card of the store and return its path."""
        return self.sample(f"card/{name}", content)

    def test_a_failed_copy_is_not_tried_again_at_every_showing(self) -> None:
        headers = self.card_file("headers.jpg", samples.jpeg_file(640, 480))  # cannot be decoded
        photo = (CARD, str(headers))
        shrink = mock.Mock(wraps=self.store.converter.shrink)
        with mock.patch.object(self.store.cache, "_converter", mock.Mock(shrink=shrink)):
            for _ in range(3):
                self.assertEqual(self.store.image_file(photo), headers, "small: the original")
        self.assertEqual(shrink.call_count, 1)
        self.assertIn("next try in", self.journal.getvalue())

    def test_the_smaller_sizes_are_not_tried_from_the_original(self) -> None:
        """A card photo the converter fails on costs one conversion, not one per size."""
        headers = self.card_file("headers.jpg", samples.jpeg_file(640, 480))
        photo = (CARD, str(headers))
        shrink = mock.Mock(wraps=self.store.converter.shrink)
        with mock.patch.object(self.store.cache, "_converter", mock.Mock(shrink=shrink)):
            for size in ("full", "card", "thumb"):
                self.assertEqual(self.store.image_file(photo, size), headers, size)
        self.assertEqual(shrink.call_count, 1)

    def test_a_failure_is_tried_again_after_a_while(self) -> None:
        headers = self.card_file("headers.jpg", samples.jpeg_file(640, 480))
        target = self.copy((CARD, str(headers)))
        self.assertFalse(self.cache.add(headers, target, 1600))
        self.assertTrue(self.cache.failed_lately(target))
        later = time.monotonic() + photo_cache.RETRY_FAILED_AFTER_S + 1
        with mock.patch("service.frame_service.photos.cache.time.monotonic", return_value=later):
            self.assertFalse(self.cache.failed_lately(target))

    def test_a_failure_of_the_surroundings_is_tried_again_soon(self) -> None:
        """A full temporary directory or a closed system says nothing about the picture."""
        photo = self.card_photos()[0]
        source, target = Path(photo[1]), self.copy(photo)
        causes = {
            "no room for the temporary file": mock.patch.object(
                self.store.converter, "_scratch", side_effect=OSError(28, "No space left")
            ),
            "the system cannot be opened for writing": mock.patch.object(
                files, "copy_into_place", side_effect=OSError(30, "Read-only file system")
            ),
            "the card was pulled": mock.patch.object(
                images, "_kind_read", side_effect=OSError(5, "Input/output error")
            ),
        }
        for cause, patch in causes.items():
            self.cache._failed.clear()
            with patch:
                self.assertFalse(self.cache.add(source, target, 1600), cause)
            self.assertTrue(self.cache.failed_lately(target), cause)
            soon = time.monotonic() + photo_cache.RETRY_NOT_NOW_AFTER_S + 1
            with mock.patch.object(time, "monotonic", return_value=soon):
                self.assertFalse(self.cache.failed_lately(target), cause)
            self.assertIn(
                f"next try in {photo_cache.RETRY_NOT_NOW_AFTER_S} s", self.journal.getvalue()
            )
        self.assertTrue(self.cache.add(source, target, 1600), "the picture itself was fine")

    def test_what_the_converter_tells_apart(self) -> None:
        shrink = self.store.converter.shrink
        headers = self.card_file("headers.jpg", samples.jpeg_file(640, 480))
        text = self.card_file("text.jpg", b"no picture at all")
        target = self.root / "copy.jpg"
        self.assertIs(shrink(headers, target, 100, 5), Shrunk.NO_PICTURE)
        self.assertIs(shrink(text, target, 100, 5), Shrunk.NO_PICTURE)
        self.assertIs(shrink(self.root / "gone.jpg", target, 100, 5), Shrunk.NOT_NOW)
        late = subprocess.TimeoutExpired("ffmpeg", 240)
        with mock.patch.object(self.store.converter, "_convert", side_effect=late):
            photo = Path(self.card_photos()[0][1])
            self.assertIs(shrink(photo, target, 100, 5), Shrunk.NO_PICTURE, "too much")
        self.assertFalse(target.exists())

    def test_the_failures_kept_are_bounded(self) -> None:
        with mock.patch.object(photo_cache, "FAILURES_KEPT", 3):
            for number in range(5):
                self.cache._note_failure(Path(f"/cache/{number}.jpg"))
        self.assertEqual(list(self.cache._failed), [Path(f"/cache/{n}.jpg") for n in (2, 3, 4)])

    def test_a_huge_original_does_not_go_out(self) -> None:
        huge = self.card_file("huge.jpg", samples.jpeg_file(8000, 6000))
        for size in ("full", "card", "thumb"):
            self.assertIsNone(self.store.image_file((CARD, str(huge)), size), size)

    def test_a_large_file_does_not_go_out(self) -> None:
        large = self.card_file("large.jpg", samples.jpeg_file(640, 480) + bytes(2000))
        self.assertTrue(photo_store.servable_original(large))
        # The copy fails for certain: the ffmpeg of Ubuntu 24.04 makes a picture of these bytes.
        shrink = mock.Mock(return_value=Shrunk.NO_PICTURE)
        converter = mock.patch.object(self.store.cache, "_converter", mock.Mock(shrink=shrink))
        with converter, mock.patch.object(photo_store, "ORIGINAL_MAX_BYTES", 1000):
            self.assertFalse(photo_store.servable_original(large))
            self.assertIsNone(self.store.image_file((CARD, str(large))))
        shrink.assert_called_once()

    def test_an_original_of_unknown_size_does_not_go_out(self) -> None:
        self.assertFalse(photo_store.servable_original(self.card_file("a.jpg", b"\xff\xd8\xff")))
        self.assertFalse(photo_store.servable_original(self.root / "card" / "gone.jpg"))
