"""Uploaded photos: storing, captioning by hand and deleting.

An upload is shrunk to the size of the screen and stored with a thumbnail. Its capture
data is saved first: shrinking removes it, and a photo without it would stay without a
caption for good.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Iterable
from pathlib import Path

from .. import files, journal
from ..device import PhotoSizes
from ..paths import Paths
from ..write_window import WriteWindow
from .calendar_day import calendar_day
from .exif import read_exif
from .images import Converter
from .library import valid_internal_name
from .outcome import Shrunk

PLACE_MAX, STEM_MAX = 80, 60
UPLOAD_QUALITY, THUMBNAIL_QUALITY = 4, 6
NAME_RETRY_S = 0.002


def clean_caption(place: object, date: object) -> tuple[str, str]:
    """Return (place, date) tidied up. An invalid date becomes ''."""
    tidy_place = " ".join(str(place or "").split())[:PLACE_MAX]
    tidy_date = str(date or "").strip()
    return tidy_place, tidy_date if calendar_day(tidy_date) else ""


def _relabelled(capture: dict[str, object], parts: dict[str, str | None]) -> dict[str, object]:
    """Return the capture data with the given parts of the caption set ('' removes, None keeps)."""
    changed = dict(capture)
    for key, value in parts.items():
        if value is not None:
            changed.pop(key, None)
            changed.update({key: value} if value else {})
    return changed


class NotStoredError(OSError):
    """An upload could not be stored although it may well be a picture. The journal says why."""


class Uploads:
    """Writes to the directories of the uploaded photos, always through the write window."""

    def __init__(
        self, paths: Paths, sizes: PhotoSizes, converter: Converter, window: WriteWindow
    ) -> None:
        """Create the writer for the directories named in `paths`."""
        self._photos = paths.internal_photos
        self._thumbnails = paths.thumbnails
        self._metadata = paths.metadata
        self._sizes = sizes
        self._converter = converter
        self._window = window

    def _claim_name(self, stem: str) -> str:
        """Create an empty photo file under a new name, so that two uploads never share one."""
        while True:
            stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{int(time.time() * 1000) % 1000:03d}"
            name = f"{stamp}-{stem}.jpg"
            try:
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                os.close(os.open(self._photos / name, flags, 0o644))
            except FileExistsError:
                time.sleep(NAME_RETRY_S)
            else:
                return name

    def store(self, received: Path, original_name: str) -> str | None:
        """Shrink an uploaded file and store it with thumbnail and capture data.

        Returns the name of the stored photo, or None if the file is no image. Raises
        NotStoredError if it could not be stored for another reason. The write
        window is open for the name and the capture data, not during the conversions (they
        open it themselves to store their result): until then the photo file stays empty,
        which the list leaves out and the tidying at start removes.
        """
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(Path(original_name).name).stem)
        stem = stem.strip("-")[:STEM_MAX] or "photo"
        capture = read_exif(received)  # before shrinking: afterwards the data is gone
        with self._window:
            self._photos.mkdir(parents=True, exist_ok=True)
            self._thumbnails.mkdir(parents=True, exist_ok=True)
            name = self._claim_name(stem)
            photo, metadata = self._photos / name, self._metadata / (name + ".json")
            noted = self._note_capture(metadata, capture)
        full = self._sizes.full_edge_px
        shrunk = noted and self._converter.shrink(received, photo, full, UPLOAD_QUALITY)
        if not shrunk:
            with self._window:
                files.remove(photo)
                files.remove(metadata)
            if shrunk is Shrunk.NO_PICTURE:
                return None
            raise NotStoredError("the upload could not be stored (see the lines before)")
        edge = self._sizes.thumbnail_edge_px
        self._converter.shrink(photo, self._thumbnails / name, edge, THUMBNAIL_QUALITY)
        return name

    def _note_capture(self, metadata: Path, capture: dict[str, object]) -> bool:
        """Write the capture data (inside the write window). False if that failed."""
        try:
            if capture:
                metadata.parent.mkdir(parents=True, exist_ok=True)
                files.write_atomic(metadata, json.dumps(capture, ensure_ascii=False))
        except OSError as error:
            journal.note("store upload", error)
            return False
        return True

    def delete(self, names: Iterable[object]) -> int:
        """Delete uploaded photos with thumbnail and capture data. Return how many were there.

        The folders are flushed before the system is closed again: a photo the user deleted
        must not be back after a power cut.
        """
        deleted = 0
        with self._window:
            for name in names:
                if not valid_internal_name(name):
                    continue
                text = str(name)
                deleted += files.remove(self._photos / text)
                files.remove(self._thumbnails / text)
                files.remove(self._metadata / (text + ".json"))
            for folder in (self._photos, self._thumbnails, self._metadata):
                if deleted and folder.is_dir():
                    files.sync_directory(folder)
        return deleted

    def label(self, names: Iterable[object], place: object, date: object) -> int:
        """Set place and date by hand for the named photos. Return how many were captioned.

        An empty value removes that part of the caption, None leaves it as each photo has it.
        """
        tidy_place, tidy_date = clean_caption(place, date)
        parts: dict[str, str | None] = {"place": None if place is None else tidy_place}
        parts["date"] = None if date is None else tidy_date
        labelled = 0
        with self._window:
            self._metadata.mkdir(parents=True, exist_ok=True)
            for name in names:
                if not valid_internal_name(name) or not (self._photos / str(name)).exists():
                    continue
                path = self._metadata / (str(name) + ".json")
                capture = _relabelled(files.read_json_object(path), parts)
                files.write_atomic(path, json.dumps(capture, ensure_ascii=False))
                labelled += 1
        return labelled
