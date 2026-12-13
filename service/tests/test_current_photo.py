"""The photo that is showing, for data parts: who gets it, and that it causes no fetch."""

from __future__ import annotations

import os
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.photos.library import CARD
from service.tests import photo_samples as samples
from service.tests.photo_samples import BERLIN, BERLIN_DEGREES, tiff_block
from service.tests.plugin_support import CONTROLLED, GOOD, JournalCase, set_answer, write_plugin
from service.tests.test_palette import BLUE, RED, bmp, split
from tests.lib import fixtures
from tests.lib.temp import temp_dir

KEYS = {"id", "taken", "place", "lat", "lon", "colors"}


class CurrentPhotoTest(JournalCase):
    """The whole service with three plugins: one may know the photo, two do not get it."""

    def setUp(self) -> None:
        super().setUp()
        root = temp_dir(self)
        plugins = root / "plugins"
        for name, uses in (
            ("mood", ["current_photo"]),
            ("denied", ["current_photo"]),
            ("plain", []),
        ):
            set_answer(write_plugin(plugins, name, CONTROLLED, uses=uses), GOOD)
        with mock.patch.dict(
            os.environ, {"ALUDRA_TEST": str(root), "ALUDRA_PLUGINS": str(plugins)}
        ):
            self.app = App(Paths.from_environment())
        paths = self.app.paths
        paths.card.mkdir(parents=True)
        paths.temporary.mkdir(parents=True, exist_ok=True)
        drawn = root / "drawn.bmp"
        drawn.write_bytes(bmp(split(RED, BLUE, 160, edge=256)))
        fixtures.convert_image(drawn, root / "drawn.jpg")
        located = tiff_block(taken="2024:05:06 10:11", position=BERLIN)
        self.file = paths.card / "a.jpg"
        self.file.write_bytes(samples.with_exif((root / "drawn.jpg").read_bytes(), located))
        (paths.card / "b.jpg").write_bytes(samples.jpeg_file())
        self.shown = self.app.photos.library.photo_id((CARD, str(self.file)))
        on = {"enabled": True}
        denied = {**on, "allow": {"current_photo": False}}
        self.app.plugins.configure({"mood": on, "denied": denied, "plain": on})

    def seen(self, name: str, due: bool = True) -> object:
        """Let the worker of a plugin look (`due`: its interval has passed). Return its photo."""
        worker = self.app.plugins._workers[name]
        if due:
            worker._pace._next = 0.0
        worker.step()
        return (worker.state.data or {})["seen"]["current_photo"]

    def test_nothing_reported_is_no_photo(self) -> None:
        self.assertIsNone(self.seen("mood"))
        self.assertIsNone(self.app.photo_access.current())

    def test_reported_photo_with_time_place_position_and_colours(self) -> None:
        self.app.presence.note_photo(self.shown)
        photo = self.seen("mood")
        assert isinstance(photo, dict)  # noqa: S101 - narrows the type for the lines below
        self.assertEqual(set(photo), KEYS)
        self.assertEqual((photo["id"], photo["lat"], photo["lon"]), (self.shown, *BERLIN_DEGREES))
        self.assertEqual(len(photo["colors"]), 2, photo["colors"])
        self.assertEqual(photo["colors"][0][1:3] > "c0", True, "mostly red")
        self.assertNotIn("a.jpg", str(photo))

    def test_only_a_plugin_that_names_it_and_may_know_it(self) -> None:
        self.app.presence.note_photo(self.shown)
        self.assertIsNone(self.seen("denied"))
        self.assertIsNone(self.seen("plain"))
        self.app.plugins.configure({"denied": {"allow": {"current_photo": True}}})
        self.assertIsNotNone(self.seen("denied", due=False))

    def test_another_photo_causes_no_fetch(self) -> None:
        worker = self.app.plugins._workers["mood"]
        self.seen("mood")
        ran = worker._started
        other = self.app.photos.library.photo_id((CARD, str(self.app.paths.card / "b.jpg")))
        self.app.presence.note_photo(other)
        self.assertTrue(worker._pace._wake.is_set(), "the workers look, as after any report")
        worker._pace.sleep(0)
        worker.step()
        self.assertEqual(worker._started, ran, "no fetch for a new photo")
        photo = self.seen("mood")
        assert isinstance(photo, dict)  # noqa: S101 - narrows the type
        self.assertEqual((photo["id"], photo["colors"]), (other, []), "the next fetch has it")

    def test_photo_that_is_gone_is_no_photo(self) -> None:
        self.app.presence.note_photo(self.shown)
        self.file.unlink()
        self.assertIsNone(self.seen("mood"))
        self.assertEqual(self.journal.getvalue(), "")
