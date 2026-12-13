"""The list of all photos: uploaded ones first, then the card.

A photo is `(kind, path)` with kind `internal` (uploaded, in the device) or `card` (card or
USB stick). Whatever outlives the moment names a photo by its `name`, not by its path:
`internal:<file name>` or `card:<path below the card>`. The pinned photo is stored so, and
the ids of the photos and the names of their shrunk copies are made from it. A name stays
the same wherever the two directories lie.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import journal
from .images import MIME_TYPES

INTERNAL, CARD = "internal", "card"
MAX_PHOTOS = 50_000
INTERNAL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.jpg")
Photo = tuple[str, str]
PATH_DIGITS, VERSION_DIGITS = 16, 8


@dataclass(frozen=True)
class PhotoList:
    """The list at one moment. `version` changes whenever the list changes."""

    version: str
    photos: list[Photo]
    internal_count: int


def valid_internal_name(name: object) -> bool:
    """Tell whether a text is a possible name of an uploaded photo (never a path)."""
    return isinstance(name, str) and INTERNAL_NAME.fullmatch(name) is not None


def _not_empty(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.stat().st_size > 0
    except OSError as error:
        journal.note("photos in the device", error, missing_ok=True)  # just deleted
        return False


def _readable_name(name: str) -> bool:
    """Tell whether a name of the card is valid UTF-8.

    Python hands bytes that are not as surrogates. Such a name cannot become an id, a name
    in the settings or text of an answer, so the photo (or folder) is left out.
    """
    try:
        name.encode()
    except UnicodeEncodeError:
        return False
    return True


def _visible_entries(directory: str) -> list[os.DirEntry[str]]:
    """Return the entries of a directory of the card that do not start with a dot.

    Entries whose name is no valid UTF-8 are left out (`_readable_name`).
    """
    try:
        with os.scandir(directory) as listing:
            visible = [entry for entry in listing if not entry.name.startswith(".")]
    except OSError as error:
        journal.note("photos on the card", error, missing_ok=True)  # no card, or just pulled
        return []
    readable = [entry for entry in visible if _readable_name(entry.name)]
    if len(readable) < len(visible):
        skipped = len(visible) - len(readable)
        journal.log(f"photos on the card: {skipped} name(s) not valid UTF-8, left out")
    return readable


def _is_photo_file(entry: os.DirEntry[str]) -> bool:
    """Tell whether an entry of the card is a regular file (not a link) named like a photo."""
    return Path(entry.name).suffix.lower() in MIME_TYPES and entry.is_file(follow_symlinks=False)


class PhotoLibrary:
    """Reads the two sources and keeps the combined list.

    The card is read again only after it was changed (an upload re-reads the internal
    directory only), and outside the lock: while that takes time, other requests get the
    list as it was.
    """

    def __init__(self, internal: Path, card: Path, card_version_file: Path) -> None:
        """Create the library. Nothing is read until first use."""
        self._internal_directory = internal
        self._card_directory = card
        self._card_version_file = card_version_file
        self._condition = threading.Condition()
        self._card: tuple[str | None, list[Photo]] = (None, [])
        self._reading_card = False
        self._internal: tuple[int | None, list[Photo]] = (None, [])
        self._internal_counter = 0
        self._combined: PhotoList | None = None
        self._by_key: tuple[str, dict[str, Photo]] = ("", {})
        self._pinned: tuple[list[Photo] | None, str, int] = (None, "", -1)
        self._listeners: list[Callable[[], None]] = []
        self.card_reloaded = threading.Event()

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Call `listener()` whenever the card has been read anew."""
        self._listeners.append(listener)

    def name(self, photo: Photo) -> str:
        """Return the name of a photo: its kind and its path below the directory of that kind."""
        kind, path = photo
        if kind == INTERNAL:
            return f"{INTERNAL}:{Path(path).name}"
        return f"{CARD}:{os.path.relpath(path, self._card_directory)}"

    def named(self, name: str) -> Photo:
        """Return the photo a name stands for (whether it exists or not)."""
        kind, _, below = name.partition(":")
        directory = self._internal_directory if kind == INTERNAL else self._card_directory
        return (kind, os.path.join(directory, below))  # noqa: PTH118 - as os.walk joins them

    def path_key(self, photo: Photo) -> str:
        """Return the part of a photo id that names the file: stable while the file stays."""
        return hashlib.sha256(self.name(photo).encode()).hexdigest()[:PATH_DIGITS]

    def photo_id(self, photo: Photo) -> str:
        """Return the id of a photo: its path key plus a part that changes with the file.

        Raises OSError if the file is gone.
        """
        status = Path(photo[1]).stat()
        state = f"{status.st_mtime_ns}|{status.st_size}".encode()
        return self.path_key(photo) + hashlib.sha256(state).hexdigest()[:VERSION_DIGITS]

    def card_version(self) -> str:
        """Return the version of the card as the mount script noted it."""
        try:
            return self._card_version_file.read_text().strip() or "0"
        except OSError:
            return "0"  # never mounted: an empty card of version 0

    def loaded_card_version(self) -> str | None:
        """Return the card version the current list was read from."""
        return self._card[0]

    def internal_names(self) -> list[str]:
        """Return the names of the uploaded photos, sorted (empty files are left out)."""
        try:
            with os.scandir(self._internal_directory) as listing:
                candidates = [entry for entry in listing if valid_internal_name(entry.name)]
        except OSError as error:
            journal.note("photos in the device", error, missing_ok=True)  # no upload yet
            return []
        return sorted(entry.name for entry in candidates if _not_empty(entry))

    def read_card(self) -> list[Photo]:
        """Return the photos on the card, sorted by path without regard to case.

        Hidden entries and links are left out. A photo card (FAT, exFAT) has no links. One
        on another file system could point at any file of the device, which the service
        would then deliver (it runs as root).
        """
        found: list[str] = []
        pending = [os.fspath(self._card_directory)]
        while pending:
            entries = _visible_entries(pending.pop())
            pending += [entry.path for entry in entries if entry.is_dir(follow_symlinks=False)]
            found += [entry.path for entry in entries if _is_photo_file(entry)]
        found.sort(key=str.lower)
        return [(CARD, path) for path in found[:MAX_PHOTOS]]

    def internal_changed(self) -> None:
        """Note that uploaded photos were added or removed."""
        with self._condition:
            self._internal_counter += 1

    def _combine(self) -> PhotoList:
        """Put the list together (under the lock). Only the changed part is read again."""
        if self._internal[0] != self._internal_counter:
            names = self.internal_names()
            photos = [(INTERNAL, str(self._internal_directory / name)) for name in names]
            self._internal = (self._internal_counter, photos)
        version = f"{self._card[0]}-{self._internal[0]}"
        if self._combined is None or self._combined.version != version:
            photos = (self._internal[1] + self._card[1])[:MAX_PHOTOS]
            self._combined = PhotoList(version, photos, len(self._internal[1]))
        return self._combined

    def _claim_card_reading(self, version: str) -> PhotoList | None:
        """Return the list if it is current or being refreshed by someone else, else None."""
        with self._condition:
            while self._card[0] != version:
                if not self._reading_card:
                    self._reading_card = True
                    return None
                if self._card[0] is not None:
                    return self._combine()
                self._condition.wait()  # the very first reading: wait for it
            return self._combine()

    def state(self) -> PhotoList:
        """Return the current list, reading the card first if it was changed."""
        version = self.card_version()
        current = self._claim_card_reading(version)
        if current is not None:
            return current
        photos: list[Photo] = []
        try:
            photos = self.read_card()
        finally:
            with self._condition:
                self._card = (version, photos)
                self._reading_card = False
                current = self._combine()
                self._condition.notify_all()
            for listener in self._listeners:
                listener()
            self.card_reloaded.set()
        return current

    def pinned_number(self, photos: list[Photo], pinned: str) -> int:
        """Return the number of the pinned photo (its name) in `photos`, or -1."""
        if not pinned:
            return -1
        cached = self._pinned
        if cached[0] is not photos or cached[1] != pinned:
            try:
                number = photos.index(self.named(pinned))
            except ValueError:
                number = -1  # the pinned photo is gone
            cached = self._pinned = (photos, pinned, number)
        return cached[2]

    def find(self, identifier: str) -> Photo | None:
        """Return the photo whose id starts with the path key in `identifier`, or None."""
        current = self.state()
        if self._by_key[0] != current.version:
            by_key = {self.path_key(photo): photo for photo in current.photos}
            self._by_key = (current.version, by_key)
        return self._by_key[1].get(identifier[:PATH_DIGITS])
