"""The photo store: one object that holds the parts and answers what the API asks.

It joins the list, the cache of shrunk copies, the captions and the uploads, and keeps
them consistent (an upload changes the list and outdates the captions).
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Callable

from .. import files, journal
from ..device import PhotoSizes
from ..paths import Paths
from ..write_window import WriteWindow
from .cache import ImageCache
from .details import PhotoDetails
from .dimensions import image_size
from .ffmpeg import Surroundings
from .images import MIME_TYPES, Converter
from .library import CARD, INTERNAL, Photo, PhotoLibrary
from .palette import Palette
from .places import PlaceNames
from .upload_room import UploadRoom
from .uploads import Uploads

PREPARE_DELAY_S = 5
FULL, SMALL, THUMBNAIL = "full", "card", "thumb"
VARIANTS = {SMALL: "k", THUMBNAIL: "t"}
LEFTOVER_SUFFIXES = (".new", ".tmp", ".tmp.jpg")
# An original in place of a copy: as large as a photo of a phone (12 MP, a few MB) and some
# room above. Qt and a browser decode that within their usual limits (Qt: 256 MB per image).
ORIGINAL_MAX_BYTES = 16 * 1024 * 1024
ORIGINAL_MAX_PIXELS = 24_000_000


def servable_original(path: Path) -> bool:
    """Tell whether an original of the card may go out in place of a shrunk copy.

    Only a picture a surface can show and decode without trouble: no HEIC (browsers cannot
    show it), not larger than ORIGINAL_MAX_BYTES and with a known size of at most
    ORIGINAL_MAX_PIXELS. A huge or unreadable original that the converter gave up on would
    otherwise reach the display and the phone whole.
    """
    if MIME_TYPES.get(path.suffix.lower()) == "image/heic":
        return False
    try:
        small_enough = path.stat().st_size <= ORIGINAL_MAX_BYTES
    except OSError as error:
        journal.note("original of a photo", error, missing_ok=True)  # the card was pulled
        return False
    size = image_size(path)
    return small_enough and size is not None and size[0] * size[1] <= ORIGINAL_MAX_PIXELS


class PhotoStore:
    """Everything about photos. The parts are public: `library`, `cache`, `details`, `uploads`."""

    def __init__(
        self, paths: Paths, sizes: PhotoSizes, window: WriteWindow, places: PlaceNames
    ) -> None:
        """Wire the parts for the directories named in `paths`."""
        self._paths = paths
        self._sizes = sizes
        self._window = window
        where = Surroundings(not paths.test, paths.hidden_from_converter, paths.converter_slice)
        self.converter = Converter(paths.temporary, window, where)
        self.library = PhotoLibrary(paths.internal_photos, paths.card, paths.card_version_file)
        self.cache = ImageCache(
            paths.image_cache,
            converter=self.converter,
            window=window,
            free_bytes=self.free_bytes,
            max_bytes=paths.limits.cache_max_bytes,
            free_min_bytes=paths.limits.free_min_bytes,
        )
        self.details = PhotoDetails(paths.metadata, places)
        self.uploads = Uploads(paths, sizes, self.converter, window)
        self.upload_room = UploadRoom(self.free_bytes, paths.limits.free_min_bytes)
        self.palette = Palette(self.converter.sample)
        self.library.subscribe(self.details.clear)
        # Told when the list of photos or a caption changed (upload, deletion, new card).
        self.changed: Callable[[], None] = lambda: None
        self.library.subscribe(self._notify)

    def _notify(self) -> None:
        self.changed()  # looked up at call time: the receiver is set after construction

    def free_bytes(self) -> int:
        """Return the free space of the data area in bytes (0 if it cannot be read)."""
        data = self._paths.data
        try:
            return shutil.disk_usage(data if data.is_dir() else "/").free
        except OSError as error:
            journal.note("free space", error)
            return 0

    def _edge(self, size: str) -> int:
        return self._sizes.card_edge_px if size == SMALL else self._sizes.thumbnail_edge_px

    def image_file(self, photo: Photo, size: str = FULL) -> Path | None:
        """Return the file to deliver for a photo in the wanted size, or None.

        Uploaded photos were shrunk on arrival and are delivered directly. Photos on the
        card come as shrunk copies from the cache. Smaller sizes are made from the full
        one, not from the original (faster). If the cache is full or the copy cannot be
        made, the next larger file is delivered instead, the original only if it is small
        enough (`servable_original`). Raises OSError if the photo is gone.
        """
        kind, path = photo
        name = self.library.name(photo)
        full: Path | None = Path(path)
        if kind == CARD:
            full = self.cache.path_for(name, Path(path))
            if not (
                files.usable(full) or self.cache.add(Path(path), full, self._sizes.full_edge_px)
            ):
                full = Path(path) if servable_original(Path(path)) else None
        if size == FULL or full is None or (kind == CARD and full == Path(path)):
            # A card photo whose full copy cannot be made: the smaller ones are made from that
            # copy, and the converter would fail on the original once more for each of them.
            return full
        if size == THUMBNAIL and kind == INTERNAL:
            thumbnail = self._paths.thumbnails / Path(path).name
            if files.usable(thumbnail):
                return thumbnail
        target = self.cache.path_for(name, Path(path), VARIANTS[size])
        made = files.usable(target) or self.cache.add(full, target, self._edge(size), full=False)
        return target if made else full

    def colours(self, photo: Photo) -> list[str]:
        """Return up to four main colours of a photo as '#rrggbb', the most frequent first.

        Computed once per photo from its shrunk copy, [] if the picture cannot be read.
        """
        try:
            identifier = self.library.photo_id(photo)
            return self.palette.colours(identifier, lambda: self.image_file(photo))
        except OSError as error:
            journal.note("colours of a photo", error, missing_ok=True)  # the photo has just gone
            return []

    def store_upload(self, received: Path, name: str) -> str | None:
        """Store an uploaded file. Returns its new name, or None if it is no image."""
        stored = self.uploads.store(received, name)
        if stored:
            self._internal_changed()
        return stored

    def delete(self, names: list[object]) -> int:
        """Delete uploaded photos. Returns how many were deleted."""
        deleted = self.uploads.delete(names)
        self.library.internal_changed()
        self.changed()
        return deleted

    def label(self, names: list[object], place: object, date: object) -> int:
        """Caption uploaded photos by hand. Returns how many were captioned."""
        labelled = self.uploads.label(names, place, date)
        # a surface that keeps the list (version 2) has to read it again: the captions are in it
        self._internal_changed()
        return labelled

    def _internal_changed(self) -> None:
        self.details.clear()
        self.library.internal_changed()
        self.changed()

    def tidy_up(self) -> None:
        """Once at start: remove what a power cut left behind in the middle of a write."""
        paths = self._paths
        checked = (
            (paths.image_cache, True),
            (paths.internal_photos, True),
            (paths.thumbnails, True),
            (paths.metadata, True),
            (paths.incoming, False),
            (paths.configuration, False),
            (paths.data, False),
        )
        leftovers = [
            path for directory, empties in checked for path in self._leftovers(directory, empties)
        ]
        leftovers += [*paths.temporary.glob("converter-*"), *paths.temporary.glob("upload-*")]
        leftovers += self._orphans(set(leftovers))
        if not leftovers:
            return
        with self._window:
            for path in leftovers:
                files.remove(path)
        journal.log(f"tidied up after an unclean end: {len(leftovers)} file(s)")

    def _orphans(self, leftovers: set[Path]) -> list[Path]:
        """Return thumbnails and capture data of uploads whose photo is missing or a leftover.

        An upload writes its capture data before the photo. A power cut in between leaves the
        photo empty (a leftover) and the capture data of nothing.
        """
        photos = self._paths.internal_photos

        def orphaned(name: str) -> bool:
            photo = photos / name
            return photo in leftovers or not photo.is_file()

        found = []
        for directory, suffix in ((self._paths.thumbnails, ""), (self._paths.metadata, ".json")):
            try:
                entries = [entry for entry in directory.iterdir() if entry.is_file()]
            except OSError as error:
                journal.note("tidy up", error, missing_ok=True)
                continue
            for entry in entries:
                name = entry.name[: -len(suffix)] if suffix else entry.name
                if entry not in leftovers and entry.name.endswith(suffix) and orphaned(name):
                    found.append(entry)
        return found

    def _leftovers(self, directory: Path, empties: bool) -> list[Path]:
        """Return temporary files, unfinished uploads and (if asked) empty images and metadata."""
        found = []
        try:
            entries = [e for e in directory.iterdir() if e.is_file() and not e.is_symlink()]
        except OSError as error:
            journal.note("tidy up", error, missing_ok=True)  # created with the first photo
            return []
        for entry in entries:
            unfinished = directory == self._paths.incoming or entry.name.endswith(LEFTOVER_SUFFIXES)
            try:
                empty = empties and entry.suffix in (".jpg", ".json") and entry.stat().st_size == 0
            except OSError as error:
                journal.note("tidy up", error, missing_ok=True)
                continue
            if unfinished or empty:
                found.append(entry)
        return found

    def prepare_card(self) -> None:
        """Shrink the photos of the card ahead of time, forever (background work).

        The write window opens per image, only for storing the finished file. If the work
        fails unexpectedly, the card counts as read anew: the supervisor starts this again,
        and it goes on with the same card instead of waiting for the next one.
        """
        while True:
            self.library.card_reloaded.wait()
            self.library.card_reloaded.clear()
            try:
                time.sleep(PREPARE_DELAY_S)
                self._prepare(self.library.state().photos, self.library.loaded_card_version())
            except BaseException:
                self.library.card_reloaded.set()
                raise

    def _targets(self, photos: list[Photo]) -> dict[Path, Path]:
        targets = {}
        for photo in photos:
            if photo[0] != CARD:
                continue
            try:
                source = Path(photo[1])
                targets[self.cache.path_for(self.library.name(photo), source)] = source
            except OSError as error:
                journal.note("prepare: photo not readable", error, missing_ok=True)  # card pulled
        return targets

    def _prepare(self, photos: list[Photo], card_version: str | None) -> None:
        targets = self._targets(photos)
        keep = frozenset(targets)
        for target, source in targets.items():
            if files.usable(target):
                continue
            self.library.state()
            if self.library.loaded_card_version() != card_version:
                return  # the card was changed
            try:
                added = self.cache.add(
                    source, target, self._sizes.full_edge_px, low_priority=True, keep=keep
                )
            except OSError as error:
                journal.note("prepare", error)  # this photo is shrunk when it is shown
                continue
            if not added and not self.cache.has_room(keep):
                journal.log("image cache full: the remaining photos are shrunk when shown")
                return
