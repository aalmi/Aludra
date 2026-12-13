"""A failed conversion tells whether the picture failed or what stands around the converter."""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path
from unittest import mock

from service.frame_service import converter_starter
from service.frame_service.photos import cache as photo_cache
from service.frame_service.photos import ffmpeg
from service.frame_service.photos.ffmpeg import Ffmpeg, Surroundings
from service.frame_service.photos.outcome import Shrunk
from service.frame_service.photos.uploads import NotStoredError
from service.tests import photo_samples as samples
from service.tests.test_photo_cache import StoreCase

FFMPEG = "service.frame_service.photos.ffmpeg"
# Stand-ins for ffmpeg: one gives up on the picture, one sees its picture taken away meanwhile.
GIVES_UP = "import sys; sys.exit(1)"
SOURCE_GOES = "import os, sys; os.unlink({source!r}); sys.exit(1)"


class OutcomeTest(StoreCase):
    """Only a failure of ffmpeg itself on a picture that is still there is the picture's."""

    def setUp(self) -> None:
        super().setUp()
        self.journal = io.StringIO()
        stack = contextlib.ExitStack()
        stack.enter_context(contextlib.redirect_stdout(self.journal))
        self.addCleanup(stack.close)
        self.picture = self.sample("card/a.jpg", samples.jpeg_file(640, 480))
        self.output = self.root / "out.jpg"

    def converter(self, script: str, before: tuple[str, ...] = ()) -> Ffmpeg:
        """Return an Ffmpeg whose program is a script. `before`: what stands in for the starter."""
        program = self.root / "ffmpeg"
        program.write_text(f"#!{sys.executable}\n{script}\n", encoding="utf-8")
        program.chmod(0o755)
        with (
            mock.patch(f"{FFMPEG}.shutil.which", return_value=None),
            mock.patch(f"{FFMPEG}.os.geteuid", return_value=1000),
        ):
            converter = Ffmpeg(str(program), Surroundings(False))
        if before:
            converter._start_of_command = list(before)
            converter._confined = True
        return converter

    def run_it(self, converter: Ffmpeg) -> Shrunk:
        return converter.run(self.picture, self.output, [], False, "jpeg")

    def test_a_converter_that_gives_up_says_no_picture(self) -> None:
        self.assertIs(self.run_it(self.converter(GIVES_UP)), Shrunk.NO_PICTURE)

    def test_a_scope_or_starter_that_fails_says_nothing_about_the_picture(self) -> None:
        """Without a namespace it was not ffmpeg that ended with an error."""
        failing = ("/bin/sh", "-c", "exit 1", "--")
        self.assertIs(self.run_it(self.converter("", failing)), Shrunk.NOT_NOW)
        self.assertIn("converter: not started (status 1)", self.journal.getvalue())

    def test_the_statuses_of_the_starter_are_not_the_picture_s(self) -> None:
        wanted = (converter_starter.EXIT_NOT_CONFINED, converter_starter.EXIT_USAGE)
        self.assertEqual(ffmpeg.STARTER_FAILED, wanted)
        for status in wanted:
            before = ("/bin/sh", "-c", f"exit {status}", "--")
            # The namespace stood (its handle arrived) and a later step of the starter failed.
            with mock.patch(f"{FFMPEG}.ending.end_namespace", return_value=True):
                self.assertIs(self.run_it(self.converter("", before)), Shrunk.NOT_NOW, status)

    def test_a_confined_converter_that_gives_up_says_no_picture(self) -> None:
        before = ("/bin/sh", "-c", "exit 1", "--")
        with mock.patch(f"{FFMPEG}.ending.end_namespace", return_value=True):
            self.assertIs(self.run_it(self.converter("", before)), Shrunk.NO_PICTURE)

    def test_a_picture_that_went_away_while_it_was_read_is_tried_again(self) -> None:
        converter = self.converter(SOURCE_GOES.format(source=str(self.picture)))
        self.assertIs(self.run_it(converter), Shrunk.NOT_NOW)

    def test_an_unknown_kind_is_no_picture_and_an_unusable_converter_not_now(self) -> None:
        converter = self.converter(GIVES_UP)
        self.assertIs(converter.run(self.picture, self.output, [], False, "svg"), Shrunk.NO_PICTURE)
        converter._start_of_command = None
        self.assertIs(self.run_it(converter), Shrunk.NOT_NOW)

    def test_the_cache_tries_again_soon_and_an_upload_is_not_called_no_image(self) -> None:
        photo = self.card_photos()[0]
        source, target = Path(photo[1]), self.copy(photo)
        not_started = mock.Mock(usable=True, run=mock.Mock(return_value=Shrunk.NOT_NOW))
        with mock.patch.object(self.store.converter, "_converter", return_value=not_started):
            self.assertFalse(self.cache.add(source, target, 1600))
            self.assertIn(
                f"next try in {photo_cache.RETRY_NOT_NOW_AFTER_S} s", self.journal.getvalue()
            )
            received = self.sample("received.jpg", source.read_bytes())
            with self.assertRaises(NotStoredError):
                self.store.store_upload(received, "a.jpg")
