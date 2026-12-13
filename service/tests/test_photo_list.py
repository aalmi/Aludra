"""The photo list: both sources, versions, the pinned photo and photo ids."""

from __future__ import annotations

import contextlib
import os
import threading
import time
import unittest
from pathlib import Path
from typing import Callable, TypeVar
from unittest import mock

from service.frame_service.photos import library as photo_library
from service.frame_service.photos.library import CARD, INTERNAL, Photo, PhotoLibrary
from service.tests import photo_samples as samples
from service.tests.photo_samples import JPEG_START
from tests.lib import fixtures
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

Result = TypeVar("Result")
LIBRARY = "service.frame_service.photos.library"
# "At once" means: without waiting for the card (that would be a second). The limit leaves
# room for a busy machine.
AT_ONCE = 0.25


def timed(call: Callable[[], Result]) -> tuple[Result, float]:
    """Return the result of `call` and how many seconds it took."""
    started = time.monotonic()
    result = call()
    return result, time.monotonic() - started


class LibraryCase(unittest.TestCase):
    """A library over an empty internal directory and a card with five photos."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        self.internal = self.root / "data" / "photos"
        self.card = self.root / "card"
        self.version_file = self.root / "run" / "aludra" / "card.version"
        for folder in (self.internal, self.card / "a", self.version_file.parent):
            folder.mkdir(parents=True)
        self.version_file.write_text("1\n")
        for number in range(5):
            (self.card / "a" / f"b{number}.JPG").write_bytes(JPEG_START)
        (self.card / "a" / ".hidden.jpg").write_bytes(b"x")
        self.library = PhotoLibrary(self.internal, self.card, self.version_file)

    def upload(self, name: str = "20240101-000000-000-x.jpg") -> Photo:
        (self.internal / name).write_bytes(JPEG_START)
        self.library.internal_changed()
        return INTERNAL, str(self.internal / name)


class PhotoListTest(LibraryCase):
    """The photo list answers at once, also while the card is being read."""

    def setUp(self) -> None:
        super().setUp()
        self.reads: list[float] = []
        self.reloads: list[str | None] = []
        read_card = self.library.read_card

        def slow_read() -> list[Photo]:
            self.reads.append(time.monotonic())
            time.sleep(1.0)
            return read_card()

        patch = mock.patch.object(self.library, "read_card", slow_read)
        patch.start()
        self.addCleanup(patch.stop)
        self.library.subscribe(lambda: self.reloads.append(self.library.loaded_card_version()))

    def test_photo_list(self) -> None:
        current = self.library.state()
        self.assertEqual((len(current.photos), current.version), (5, "1-0"))
        self.assertEqual((len(self.reads), current.internal_count), (1, 0))
        self.assertTrue(self.library.card_reloaded.is_set())
        self.upload()
        current, seconds = timed(self.library.state)
        self.assertEqual((len(current.photos), current.photos[0][0]), (6, INTERNAL))
        self.assertEqual((current.version, current.internal_count), ("1-1", 1))
        self.assertEqual(len(self.reads), 1, "an upload does not read the card again")
        self.assertLess(seconds, AT_ONCE)
        self.assertIs(self.library.state().photos, current.photos, "unchanged: the same list")
        self.card_changes()
        self.pinned_photo()

    def card_changes(self) -> None:
        (self.card / "a" / "new.png").write_bytes(b"x")
        self.version_file.write_text("2\n")
        first = threading.Thread(target=self.library.state)
        first.start()
        wait_until(lambda: len(self.reads) == 2, timeout=5)
        current, seconds = timed(self.library.state)
        self.assertEqual(current.version, "1-1", "while reading: the list as it was")
        self.assertLess(seconds, AT_ONCE)
        self.assertEqual(len(self.reads), 2)
        first.join()
        current = self.library.state()
        self.assertEqual((current.version, len(current.photos)), ("2-1", 7))
        self.assertEqual((len(self.reads), self.reloads), (2, ["1", "2"]))

    def pinned_photo(self) -> None:
        photos = self.library.state().photos
        uploaded = Path(photos[0][1]).name
        self.assertEqual(self.library.pinned_number(photos, "card:a/b2.JPG"), 3)
        self.assertEqual(self.library.pinned_number(photos, "internal:" + uploaded), 0)
        self.assertEqual(self.library.pinned_number(photos, "card:" + uploaded), -1)
        self.assertEqual(self.library.pinned_number(photos, "card:does/not/exist.jpg"), -1)
        self.assertEqual(self.library.pinned_number(photos, ""), -1)
        self.assertEqual(self.library.pinned_number(photos[1:], "card:a/b2.JPG"), 2)

    def test_first_reading_makes_everyone_wait(self) -> None:
        answers: list[int] = []
        threads = [
            threading.Thread(target=lambda: answers.append(len(self.library.state().photos)))
            for _ in range(4)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(answers, [5, 5, 5, 5])
        self.assertEqual(len(self.reads), 1, "the card is read by one of them only")


class CardAndInternalTest(LibraryCase):
    """What counts as a photo in the two sources."""

    def test_card_is_sorted_without_regard_to_case(self) -> None:
        for name in ("Zoo/1.jpeg", "apple/2.PNG", "Berlin/3.webp", "c.gif", "d.heic", "e.HEIF"):
            path = self.card / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"x")
        for name in ("notes.txt", "film.mp4", "x.jpg.part", ".Trash/old.jpg", "apple/.thumb.jpg"):
            path = self.card / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"x")
        found = [str(Path(path).relative_to(self.card)) for kind, path in self.library.read_card()]
        expected = [f"a/b{number}.JPG" for number in range(5)]
        expected += ["apple/2.PNG", "Berlin/3.webp", "c.gif", "d.heic", "e.HEIF", "Zoo/1.jpeg"]
        self.assertEqual(found, expected)
        self.assertEqual({kind for kind, _ in self.library.read_card()}, {CARD})

    def test_links_on_the_card_are_left_out(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("password=x\n")
        (outside / "photo.jpg").write_bytes(JPEG_START)
        (self.card / "secret.jpg").symlink_to(outside / "secret.txt")
        (self.card / "a" / "b0-again.jpg").symlink_to(self.card / "a" / "b0.JPG")
        (self.card / "linked").symlink_to(outside, target_is_directory=True)
        (self.card / "folder.jpg").mkdir()
        found = [str(Path(path).relative_to(self.card)) for _, path in self.library.read_card()]
        self.assertEqual(found, [f"a/b{number}.JPG" for number in range(5)])

    def test_names_that_are_not_utf8_are_left_out(self) -> None:
        # macOS refuses such names, a FAT card on Linux hands them out: os.scandir is stood in.
        broken = "\udcff\udcfe.jpg"  # the bytes ff fe as Python hands them out
        real_scandir = os.scandir

        def scandir(directory: str) -> object:
            entries = list(real_scandir(directory))
            if directory != str(self.card):
                return contextlib.nullcontext(entries)
            fake = mock.Mock(
                path=f"{directory}/{broken}", is_file=lambda **_: True, is_dir=lambda **_: False
            )
            fake.name = broken
            return contextlib.nullcontext([*entries, fake])

        with (
            mock.patch(f"{LIBRARY}.os.scandir", scandir),
            mock.patch(f"{LIBRARY}.journal.log") as log,
        ):
            photos = self.library.state().photos
            keys = [self.library.path_key(photo) for photo in photos]
        self.assertEqual(len(keys), 5, "the list is still made, without the broken name")
        log.assert_called_once_with("photos on the card: 1 name(s) not valid UTF-8, left out")

    def test_card_that_is_not_there(self) -> None:
        missing = PhotoLibrary(self.internal, self.root / "none", self.root / "none.version")
        self.assertEqual(missing.card_version(), "0")
        current = missing.state()
        self.assertEqual((current.version, current.photos), ("0-0", []))
        self.version_file.write_text("")
        self.assertEqual(self.library.card_version(), "0")

    def test_list_is_limited(self) -> None:
        with mock.patch.object(photo_library, "MAX_PHOTOS", 3):
            self.assertEqual(len(self.library.read_card()), 3)
            self.upload()
            current = self.library.state()
        self.assertEqual([kind for kind, _ in current.photos], [INTERNAL, CARD, CARD])

    def test_internal_list_ignores_empty_and_invalid_names(self) -> None:
        good = ["20240101-000000-000-a.jpg", "20240101-000000-001-b_c.d.jpg", "Z.jpg"]
        bad = [".hidden.jpg", "a b.jpg", "x.png", "x.JPG", "-x.jpg", "x.jpg.tmp", "ü.jpg"]
        for name in good + bad:
            (self.internal / name).write_bytes(JPEG_START)
        (self.internal / "empty.jpg").write_bytes(b"")
        (self.internal / ("x" * 130 + ".jpg")).write_bytes(JPEG_START)
        self.assertEqual(self.library.internal_names(), sorted(good))
        self.assertEqual(self.library.state().internal_count, 3)
        missing = PhotoLibrary(self.root / "none", self.card, self.version_file)
        self.assertEqual(missing.internal_names(), [])

    def test_valid_internal_name(self) -> None:
        for name in ("a.jpg", "20240101-000000-000-x.jpg", "A_b-c.d.jpg"):
            self.assertTrue(photo_library.valid_internal_name(name), name)
        for value in ("../a.jpg", "a/b.jpg", "/a.jpg", "a.jpg\n", "", ".jpg", "a.jpeg", 5, None):
            self.assertFalse(photo_library.valid_internal_name(value), value)


class PhotoIdTest(LibraryCase):
    """A photo id names the file and changes with its content."""

    def test_name(self) -> None:
        photo = self.library.state().photos[2]
        uploaded = self.upload()
        self.assertEqual(self.library.name(photo), "card:a/b2.JPG")
        self.assertEqual(self.library.name(uploaded), "internal:20240101-000000-000-x.jpg")
        for known in (photo, uploaded, (CARD, str(self.card / "gone.jpg"))):
            self.assertEqual(self.library.named(self.library.name(known)), known)

    def test_id_stays_when_the_card_lies_elsewhere(self) -> None:
        identifier = self.library.photo_id(self.library.state().photos[2])
        moved = self.root / "elsewhere"
        self.card.rename(moved)
        there = PhotoLibrary(self.internal, moved, self.version_file)
        self.assertEqual(there.photo_id((CARD, str(moved / "a" / "b2.JPG"))), identifier)

    def test_photo_id(self) -> None:
        photo = self.library.state().photos[2]
        identifier = self.library.photo_id(photo)
        self.assertRegex(identifier, r"^[0-9a-f]{24}$")
        self.assertEqual(identifier[:16], self.library.path_key(photo))
        self.assertEqual(self.library.photo_id(photo), identifier)
        Path(photo[1]).write_bytes(JPEG_START + b"changed")
        changed = self.library.photo_id(photo)
        self.assertEqual(changed[:16], identifier[:16], "the path key stays")
        self.assertNotEqual(changed[16:], identifier[16:], "the version part follows the file")
        self.assertNotEqual(self.library.path_key((INTERNAL, photo[1])), identifier[:16])
        Path(photo[1]).unlink()
        with self.assertRaises(OSError):
            self.library.photo_id(photo)

    def test_find(self) -> None:
        photos = self.library.state().photos
        identifiers = [self.library.photo_id(photo) for photo in photos]
        self.assertEqual(len(set(identifiers)), 5)
        self.assertEqual([self.library.find(identifier) for identifier in identifiers], photos)
        self.assertEqual(self.library.find(identifiers[1][:16] + "00000000"), photos[1])
        self.assertEqual(self.library.find(identifiers[1][:16]), photos[1])
        for unknown in ("", "0" * 24, identifiers[1][:15], "../../etc/passwd"):
            self.assertIsNone(self.library.find(unknown), unknown)
        uploaded = self.upload()
        self.assertEqual(self.library.find(self.library.photo_id(uploaded)), uploaded)
        self.assertEqual(self.library.find(identifiers[4]), photos[4])


class StoreAndListTest(unittest.TestCase):
    """Uploading, captioning and deleting through the store keeps list and captions current."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        fixtures.write_data_dir(self.root, photos=1)
        self.store = samples.photo_store(self.root)
        tiff = samples.tiff_block(taken="2024:05:06 10:11:12")
        jpeg = (fixtures.photo_cache() / "bild1.jpg").read_bytes()
        self.received = self.root / "run" / "upload-1.jpg"
        self.received.write_bytes(samples.with_exif(jpeg, tiff))

    def test_upload_label_delete(self) -> None:
        self.assertEqual(self.store.library.state().version, "1-0")
        name = self.store.store_upload(self.received, "a.jpg")
        current = self.store.library.state()
        self.assertEqual(
            (current.version, current.internal_count, len(current.photos)), ("1-1", 1, 2)
        )
        photo = current.photos[0]
        self.assertEqual(photo, (INTERNAL, str(self.root / "data" / "photos" / str(name))))
        caption = self.store.details.caption(photo)
        self.assertEqual((caption.manual_date, caption.place), (None, ""))
        self.assertEqual(time.strftime("%Y-%m-%d", caption.taken or time.gmtime(0)), "2024-05-06")
        self.assertEqual(self.store.label([name, "../x.jpg"], "Musterstadt", "2020-01-02"), 1)
        caption = self.store.details.caption(photo)
        self.assertEqual((str(caption.manual_date), caption.place), ("2020-01-02", "Musterstadt"))
        self.assertIsNone(caption.taken)
        # a caption changes the list: surfaces that keep it must read it again
        self.assertEqual(self.store.library.state().version, "1-2")
        self.assertEqual(self.store.delete([name, "missing.jpg"]), 1)
        current = self.store.library.state()
        self.assertEqual(
            (current.version, current.internal_count, len(current.photos)), ("1-3", 0, 1)
        )

    def test_refused_upload_changes_nothing(self) -> None:
        self.received.write_bytes(b"#EXTM3U\nhttp://127.0.0.1/x\n")
        self.assertIsNone(self.store.store_upload(self.received, "a.jpg"))
        self.assertEqual(self.store.library.state().version, "1-0")

    def test_free_bytes(self) -> None:
        self.assertGreater(self.store.free_bytes(), 0)
