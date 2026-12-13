"""The image cache, the recognition of images and the tidying up at start."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

from service.frame_service.photos import images
from service.frame_service.photos import store as photo_store
from service.frame_service.photos.library import CARD, INTERNAL, Photo
from service.tests import photo_samples as samples
from service.tests.photo_samples import JPEG_START
from tests.lib import fixtures
from tests.lib.jpeg import jpeg_size
from tests.lib.temp import temp_dir

NOT_IMAGES = {
    "list.jpg": b"#EXTM3U\nhttp://127.0.0.1/x\n",
    "film.jpg": b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41",
    "x.svg": b"<svg/>",
    "empty.jpg": b"",
    "text.png": b"BMW is not a picture",
    "concat.jpg": b"ffconcat version 1.0\nfile /etc/passwd\n",
    "avi.webp": b"RIFF\x10\x00\x00\x00AVI LIST",
}
HEADERS_ONLY = {
    "w.webp": (b"RIFF\x10\x00\x00\x00WEBPVP8 ", "webp"),
    "a.avif": (b"\x00\x00\x00\x1cftypavif\x00\x00\x00\x00avifmif1miaf", "heif"),
    "i.heic": (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic", "heif"),
    "s.heic": (b"\x00\x00\x00\x18ftypmif1\x00\x00\x00\x00mif1heic", "heif"),
}
# Files in the data directory that have to survive the clean-up at start, and half-written
# ones that have to go.
GOOD_FILES = {
    "data/photos/20240101-000000-000-good.jpg": JPEG_START + b"x" * 50,
    "data/cache/" + "a" * 40 + ".jpg": JPEG_START + b"x",
    "data/meta/20240101-000000-000-good.jpg.json": b"{}",
    "data/place-names.json": b"{}",
    "data/configuration/settings.json": b'{"core": {"interval_s": 12}}',
    "data/configuration/empty.json": b"",
    "run/other.jpg": b"x",
}
LEFTOVERS = {
    "data/photos/20240101-000000-001-empty.jpg": b"",
    "data/photos/20240101-000000-002-half.jpg.tmp.jpg": b"\xff\xd8",
    "data/photos/.20240101-x.jpg.1-2.tmp": b"\xff\xd8",
    "data/cache/" + "b" * 40 + ".jpg": b"",
    "data/cache/" + "c" * 40 + ".jpg.tmp.jpg": b"xx",
    "data/thumbs/20240101-000000-001-empty.jpg": b"",
    "data/meta/x.jpg.json.new": b"{",
    "data/meta/.x.jpg.json.1-2.new": b"{",
    "data/meta/y.jpg.json": b"",
    "data/meta/20240101-000000-001-empty.jpg.json": b'{"taken": "2024:01:01 00:00"}',
    "data/thumbs/20240101-000000-004-gone.jpg": JPEG_START + b"x",
    "data/incoming/upload-1-2.jpg": b"x" * 1000,
    "data/configuration/settings.json.new": b'{"co',
    "data/configuration/.settings.json.1-2.new": b'{"co',
    "data/place-names.json.new": b"{",
    "run/converter-1.jpg": b"x",
    "run/converter-1.bmp": b"x",
    "run/upload-123.jpg": b"x",
}


class StoreCase(unittest.TestCase):
    """A photo store in a data directory of its own, with photos on the card."""

    environment: ClassVar[dict[str, str]] = {}
    photos: ClassVar[int] = 2

    def setUp(self) -> None:
        self.root = temp_dir(self)
        fixtures.write_data_dir(self.root, photos=self.photos)
        self.store = samples.photo_store(self.root, **self.environment)
        self.cache = self.store.cache

    def sample(self, name: str, content: bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def card_photos(self) -> list[Photo]:
        return self.store.library.state().photos

    def copy(self, photo: Photo, variant: str = "") -> Path:
        """Return where the cache keeps the shrunk copy of a photo."""
        return self.cache.path_for(self.store.library.name(photo), Path(photo[1]), variant)

    def edge(self, path: Path | None) -> int:
        """Return the longest edge of a delivered JPEG file."""
        return max(jpeg_size(path.read_bytes())) if path else 0


class PreparationRestartTest(StoreCase):
    """The preparation of the card failed unexpectedly and is started again."""

    def test_it_goes_on_with_the_card_that_is_there(self) -> None:
        self.store.library.state()  # the card is read
        calls: list[int] = []

        def failing_once(photos: list[Photo], _version: str | None) -> None:
            calls.append(len(photos))
            raise RuntimeError("invented") if len(calls) == 1 else SystemExit

        with (
            mock.patch.object(photo_store, "PREPARE_DELAY_S", 0),
            mock.patch.object(self.store, "_prepare", failing_once),
        ):
            with self.assertRaises(RuntimeError):
                self.store.prepare_card()
            self.assertTrue(self.store.library.card_reloaded.is_set(), "not waiting for a card")
            with self.assertRaises(SystemExit):
                self.store.prepare_card()  # what the supervisor does after its pause
        self.assertEqual(calls, [self.photos, self.photos])


class CacheLimitTest(StoreCase):
    """The cache stays below its size limit and never eats the last free space."""

    environment: ClassVar[dict[str, str]] = {"ALUDRA_CACHE_MAX": "1500000"}

    def setUp(self) -> None:
        super().setUp()
        self.cache.directory.mkdir(parents=True)
        for number in range(10):
            path = self.cache.directory / f"{number:040d}.jpg"
            path.write_bytes(b"x" * 300000)
            os.utime(path, (1000000 + number, 1000000 + number))

    def cached(self) -> list[str]:
        return sorted(path.name for path in self.cache.directory.glob("*.jpg"))

    def test_cache_limits(self) -> None:
        everything = frozenset(self.cache.directory.glob("*.jpg"))
        self.assertFalse(self.cache.has_room(everything), "all protected: no room")
        self.assertEqual(len(self.cached()), 10, "... and nothing removed")
        self.assertTrue(self.cache.has_room(), "over the limit: the oldest ones go")
        left = self.cached()
        self.assertEqual(left, [f"{number:040d}.jpg" for number in range(10 - len(left), 10)])
        self.assertTrue(3 <= len(left) <= 5, left)
        photos = self.card_photos()
        target = self.copy(photos[0])
        self.assertEqual(self.store.image_file(photos[0]), target)
        self.assertGreater(target.stat().st_size, 1000)
        # the disk is "full": even an empty cache would not make enough room
        self.cache.free_min_bytes = self.store.free_bytes() + 10**12
        target = self.copy(photos[1])
        self.assertEqual(self.store.image_file(photos[1]), Path(photos[1][1]))
        self.assertFalse(target.exists())
        self.assertGreaterEqual(len(self.cached()), 4, "emptying the cache would not help")

    def test_added_images_count(self) -> None:
        self.assertTrue(self.cache.has_room())
        source = Path(self.card_photos()[0][1])
        for number in range(40):
            self.cache.add(source, self.cache.directory / f"new{number}.jpg", 1600)
        total = sum(size for _, size, _ in self.cache.entries())
        self.assertLessEqual(total, self.cache.max_bytes + 400_000)
        self.assertTrue((self.cache.directory / "new39.jpg").exists(), "the newest image stays")
        self.assertEqual([path.name for path in self.cache.directory.glob(".*")], [])

    def test_a_copy_another_request_wrote_first_counts_once(self) -> None:
        self.assertTrue(self.cache.has_room())
        source, target = Path(self.card_photos()[0][1]), self.cache.directory / "new.jpg"
        self.assertTrue(self.cache.add(source, target, 1600))
        counted = self.cache._total
        self.assertTrue(self.cache.add(source, target, 1600), "the copy is there")
        self.assertEqual(self.cache._total, counted)
        self.assertEqual(counted, sum(size for _, size, _ in self.cache.entries()))

    def test_entries_skip_what_is_no_cached_image(self) -> None:
        (self.cache.directory / ".hidden.jpg").write_bytes(b"x")
        (self.cache.directory / "notes.txt").write_bytes(b"x")
        self.assertEqual(len(self.cache.entries()), 10)
        self.assertEqual({size for _, size, _ in self.cache.entries()}, {300000})
        shutil.rmtree(self.cache.directory)
        self.assertEqual(self.cache.entries(), [])
        self.assertTrue(self.cache.has_room())


class ImageFileTest(StoreCase):
    """Which file is delivered for a photo in which size."""

    def test_card_photo_in_three_sizes(self) -> None:
        photo = self.card_photos()[0]
        delivered = {size: self.store.image_file(photo, size) for size in ("full", "card", "thumb")}
        self.assertEqual(
            {size: self.edge(path) for size, path in delivered.items()},
            {"full": 1600, "card": 640, "thumb": 320},
        )
        self.assertEqual(delivered["full"], self.copy(photo))
        self.assertEqual(delivered["card"], self.copy(photo, "k"))
        self.assertEqual(delivered["thumb"], self.copy(photo, "t"))
        self.assertEqual(len(self.cache.entries()), 3)
        self.assertEqual(self.store.image_file(photo), delivered["full"])
        self.assertEqual(len(self.cache.entries()), 3, "made once, then served from the cache")

    def test_empty_cache_file_is_rebuilt(self) -> None:
        photo = self.card_photos()[0]
        target = self.store.image_file(photo)
        self.assertIsNotNone(target)
        target = self.copy(photo)
        target.write_bytes(b"")  # what a power cut without fsync leaves
        self.assertEqual(self.store.image_file(photo), target)
        self.assertEqual(target.read_bytes()[:3], JPEG_START)
        self.assertGreater(target.stat().st_size, 1000)
        self.assertEqual(list(self.cache.directory.glob(".*")), [])

    def test_cache_name_follows_the_file(self) -> None:
        photo = self.card_photos()[0]
        before = self.copy(photo)
        self.assertRegex(before.name, r"^[0-9a-f]{40}\.jpg$")
        self.assertRegex(self.copy(photo, "k").name, r"^[0-9a-f]{40}-k\.jpg$")
        self.assertEqual(self.copy(photo), before)
        os.utime(photo[1], (1_600_000_000, 1_600_000_000))
        self.assertNotEqual(self.copy(photo), before)

    def test_uploaded_photo(self) -> None:
        name = self.store.store_upload(Path(self.card_photos()[0][1]), "a.jpg")
        photo = (INTERNAL, str(self.store.library.state().photos[0][1]))
        self.assertEqual(Path(photo[1]).name, name)
        self.assertEqual(self.store.image_file(photo), Path(photo[1]))
        thumbnail = self.store.image_file(photo, "thumb")
        self.assertEqual(thumbnail, self.root / "data" / "thumbs" / str(name))
        self.assertEqual(self.edge(self.store.image_file(photo, "card")), 640)
        (self.root / "data" / "thumbs" / str(name)).write_bytes(b"")
        rebuilt = self.store.image_file(photo, "thumb")
        self.assertEqual(rebuilt, self.copy(photo, "t"))
        self.assertEqual(self.edge(rebuilt), 320)

    def test_full_cache_falls_back(self) -> None:
        card_photo = self.card_photos()[1]
        cached = self.store.image_file(card_photo)
        picture = self.root / "picture.jpg"
        shutil.copy(fixtures.photo_cache() / "bild1.jpg", picture)
        self.cache.free_min_bytes = self.store.free_bytes() + 10**12
        for size in ("full", "card", "thumb"):
            self.assertEqual(self.store.image_file((INTERNAL, str(picture)), size), picture, size)
            self.assertEqual(self.store.image_file(card_photo, size), cached, size)
        self.assertEqual(len(self.cache.entries()), 1)

    def test_what_cannot_be_shrunk(self) -> None:
        fake = self.sample("card/fake.jpg", NOT_IMAGES["list.jpg"])
        self.assertIsNone(self.store.image_file((CARD, str(fake))), "a playlist does not go out")
        self.assertIsNone(self.store.image_file((CARD, str(fake)), "card"))
        heic = self.sample("card/broken.heic", HEADERS_ONLY["i.heic"][0])
        journal = io.StringIO()
        with contextlib.redirect_stdout(journal):
            self.assertIsNone(self.store.image_file((CARD, str(heic))), "no HEIC original")
            self.assertIsNone(self.store.image_file((CARD, str(heic)), "thumb"))
        self.assertEqual(self.cache.entries(), [])
        with self.assertRaises(OSError):
            self.store.image_file((CARD, str(self.root / "card" / "gone.jpg")))

    def test_preparing_the_card(self) -> None:
        photos = self.card_photos()
        targets = [self.copy(photo) for photo in photos]
        self.store._prepare(photos, "other card")
        self.assertEqual(self.cache.entries(), [], "the card was changed: nothing is prepared")
        self.store._prepare(photos, self.store.library.loaded_card_version())
        self.assertEqual([self.edge(target) for target in targets], [1600, 1600])
        self.cache.free_min_bytes = self.store.free_bytes() + 10**12
        extra = self.sample("card/z.jpg", (fixtures.photo_cache() / "bild3.jpg").read_bytes())
        journal = io.StringIO()
        with contextlib.redirect_stdout(journal):
            self.store._prepare([*photos, (CARD, str(extra))], "1")
        self.assertIn("image cache full", journal.getvalue())
        self.assertEqual(len(self.cache.entries()), 2, "the prepared images are not sacrificed")


class ImageDetectionTest(StoreCase):
    """Only real images are accepted, whatever the file name says."""

    def converted(self, image_format: str) -> Path:
        bitmap = self.root / "samples" / "source.bmp"
        if not bitmap.exists():
            bitmap.parent.mkdir(exist_ok=True)
            fixtures.write_bmp(bitmap, 64, 48, seed=7)
        target = bitmap.with_name(f"a.{image_format}")
        fixtures.convert_image(bitmap, target, image_format)
        return target

    def test_real_images(self) -> None:
        found = {kind: images.image_kind(self.converted(kind)) for kind in ("png", "gif", "tiff")}
        found["bmp"] = images.image_kind(self.converted("bmp"))
        found["jpg"] = images.image_kind(self.root / "card" / "bild1.jpg")
        expected = {"png": "png", "gif": "gif", "tiff": "tiff", "bmp": "bmp", "jpg": "jpeg"}
        self.assertEqual(found, expected)

    def test_real_heic(self) -> None:
        if not samples.converter_reads_heic():
            self.skipTest(samples.HEIC_UNREADABLE)
        self.assertEqual(images.image_kind(samples.HEIC), "heif")
        target = self.root / "data" / "heic.jpg"
        self.assertTrue(self.store.converter.shrink(samples.HEIC, target, 320, 6))
        self.assertEqual(jpeg_size(target.read_bytes()), (320, 240), "the whole picture")

    def test_headers_and_fakes(self) -> None:
        for name, (content, kind) in HEADERS_ONLY.items():
            self.assertEqual(images.image_kind(self.sample(f"samples/{name}", content)), kind, name)
        for name, content in NOT_IMAGES.items():
            self.assertEqual(images.image_kind(self.sample(f"samples/{name}", content)), "", name)
        self.assertEqual(images.image_kind(self.root / "samples" / "missing.jpg"), "")
        self.assertEqual(images.image_kind(self.root), "")
        self.assertEqual(images.kind_of(samples.gif_file(1, 1, b"GIF87a")), "gif")
        self.assertEqual(images.kind_of(b"MM\x00*\x00\x00\x00\x08"), "tiff")
        self.assertEqual(images.kind_of(b"BM" + b"\x00" * 30), "")

    def test_shrinking(self) -> None:
        target = self.root / "data" / "x" / "out.jpg"
        playlist = self.sample("samples/list.jpg", NOT_IMAGES["list.jpg"])
        self.assertFalse(self.store.converter.shrink(playlist, target, 320, 6))
        self.assertFalse(target.parent.exists(), "a refused file leaves nothing behind")
        self.assertTrue(self.store.converter.shrink(self.converted("png"), target, 320, 6))
        self.assertEqual(target.read_bytes()[:3], JPEG_START)
        self.assertEqual([path.name for path in target.parent.iterdir()], ["out.jpg"])
        self.assertEqual(list((self.root / "run").glob("converter-*")), [])

    def test_shrinking_keeps_the_proportions(self) -> None:
        target = self.root / "data" / "out.jpg"
        source = self.root / "card" / "bild2.jpg"  # 1600 x 2400, upright
        self.assertTrue(self.store.converter.shrink(source, target, 300, 6))
        self.assertEqual(jpeg_size(target.read_bytes()), (200, 300))
        target.write_bytes(b"kept")
        self.assertTrue(self.store.converter.shrink(source, target, 300, 6, keep_existing=True))
        self.assertEqual(target.read_bytes(), b"kept", "another request was faster")
        self.assertTrue(self.store.converter.shrink(source, target, 300, 6))
        self.assertEqual(target.read_bytes()[:3], JPEG_START)


class StartupCleanupTest(StoreCase):
    """Half-written files of an interrupted run are removed when the service starts."""

    photos: ClassVar[int] = 0

    def test_cleanup(self) -> None:
        for folder in ("cache", "photos", "thumbs", "meta", "incoming"):
            (self.root / "data" / folder).mkdir(parents=True)
        good = [self.sample(name, content) for name, content in GOOD_FILES.items()]
        leftovers = [self.sample(name, content) for name, content in LEFTOVERS.items()]
        journal = io.StringIO()
        with contextlib.redirect_stdout(journal):
            self.store.tidy_up()
        still_there = [str(path.relative_to(self.root)) for path in leftovers if path.exists()]
        self.assertEqual(still_there, [])
        self.assertEqual([path for path in good if not path.exists()], [])
        self.assertEqual(
            journal.getvalue().strip(), f"tidied up after an unclean end: {len(LEFTOVERS)} file(s)"
        )
        self.assertEqual(self.store.library.internal_names(), ["20240101-000000-000-good.jpg"])

    def test_nothing_to_tidy_up(self) -> None:
        before = sorted((self.root / "data").rglob("*"))
        journal = io.StringIO()
        with contextlib.redirect_stdout(journal):
            self.store.tidy_up()
        self.assertEqual(journal.getvalue(), "")
        self.assertEqual(sorted((self.root / "data").rglob("*")), before)
