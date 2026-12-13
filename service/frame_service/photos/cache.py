"""The cache of shrunk copies of the photos on the card.

Originals on the card are far larger than the screen. Each one is shrunk once and kept in
the data area. The cache stays below a size limit and always leaves room on the disk,
which it shares with the system and the uploaded photos.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from .. import files, journal
from ..write_window import WriteWindow
from .images import Converter
from .outcome import Shrunk

MEBIBYTE = 1024 * 1024
FULL_QUALITY, SMALL_QUALITY = 4, 5
Keep = Optional[frozenset[Path]]
Entry = tuple[float, int, Path]  # modification time, size, path
# A copy whose conversion failed is not tried again for a while: a picture the converter gives
# up on after minutes would otherwise cost those minutes at every showing (and the preparation
# of the card would retry it forever). The name of a copy changes with its photo, so a photo
# put back on the card in a better state is tried at once. Bounded, as the card is.
RETRY_FAILED_AFTER_S = 6 * 3600
# When the surroundings failed and not the picture (card pulled, no room for the temporary
# file, system not writable), the copy is tried again soon. Not at once, so that a slideshow
# does not ask the converter at every showing while the cause lasts.
RETRY_NOT_NOW_AFTER_S = 60
FAILURES_KEPT = 5000


def copy_name(name: str, status: os.stat_result, variant: str = "") -> str:
    """Return the file name of the shrunk copy of a photo with this name and file state."""
    identity = f"{name}|{status.st_mtime_ns}|{status.st_size}".encode()
    digest = hashlib.sha1(identity, usedforsecurity=False).hexdigest()
    return f"{digest}-{variant}.jpg" if variant else f"{digest}.jpg"


class ImageCache:
    """Stores shrunk copies and removes the oldest ones when space runs short."""

    def __init__(  # noqa: PLR0913 - the cache needs all of its surroundings once
        self,
        directory: Path,
        *,
        converter: Converter,
        window: WriteWindow,
        free_bytes: Callable[[], int],
        max_bytes: int,
        free_min_bytes: int,
    ) -> None:
        """Create the cache in `directory`. Nothing is read until first use."""
        self.directory = directory
        self.max_bytes = max_bytes
        self.free_min_bytes = free_min_bytes
        self._converter = converter
        self._window = window
        self._free_bytes = free_bytes
        self._lock = threading.Lock()
        self._total: int | None = None  # bytes in the cache, None: not counted yet
        self._failed: dict[Path, float] = {}  # copy -> monotonic time of the next try

    def path_for(self, name: str, photo: Path, variant: str = "") -> Path:
        """Return where the copy of a photo lives (`variant`: '' full, 'k' card, 't' thumbnail).

        `name` is the name of the photo in the library, `photo` its file. The copy is found
        again wherever the photos lie. Its name changes when the photo changes, and the
        outdated copy is removed some day by `has_room`.
        """
        return self.directory / copy_name(name, photo.stat(), variant)

    def entries(self) -> list[Entry]:
        """Return all images in the cache."""
        found = []
        try:
            with os.scandir(self.directory) as listing:
                candidates = [e for e in listing if e.name.endswith(".jpg") and e.name[0] != "."]
        except OSError as error:
            journal.note("image cache", error, missing_ok=True)  # no cache yet
            return []
        for entry in candidates:
            try:
                status = entry.stat()
            except OSError as error:
                journal.note("image cache", error, missing_ok=True)  # just removed
                continue
            found.append((status.st_mtime, status.st_size, Path(entry.path)))
        return found

    def _fits(self, total: int, free: int) -> bool:
        return total <= self.max_bytes and free >= self.free_min_bytes

    def _victims(self, entries: list[Entry], total: int, free: int, keep: Keep) -> list[Entry]:
        """Return the oldest images whose removal makes room again."""
        spare = [entry for entry in entries if not (keep and entry[2] in keep)]
        excess = total - self.max_bytes
        short = self.free_min_bytes - free
        if short <= sum(size for _, size, _ in spare):
            # otherwise the disk is full for other reasons: emptying the cache would not help
            excess = max(excess, short)
        if excess <= 0:
            return []
        excess += min(64 * MEBIBYTE, self.max_bytes // 8)  # some slack, to tidy up less often
        victims = []
        for entry in spare:
            if excess <= 0:
                break
            victims.append(entry)
            excess -= entry[1]
        return victims

    def has_room(self, keep: Keep = None) -> bool:
        """Tell whether another image fits, removing the oldest ones if needed.

        `keep`: paths that are not removed (preparing a card must not eat its own images).
        """
        with self._lock:
            if self._total is None:
                self._total = sum(size for _, size, _ in self.entries())
            free = self._free_bytes()
            if self._fits(self._total, free):
                return True
            entries = sorted(self.entries())
            self._total = sum(size for _, size, _ in entries)
            victims = self._victims(entries, self._total, free, keep)
            if victims:
                free += self._remove(victims)
            return self._fits(self._total, free)

    def _remove(self, victims: list[Entry]) -> int:
        freed = 0
        with self._window:
            for _, size, path in victims:
                if files.remove(path):
                    freed += size
        self._total = (self._total or 0) - freed
        return freed

    def add(  # noqa: PLR0913 - one call describes one conversion completely
        self,
        source: Path,
        target: Path,
        edge_px: int,
        *,
        full: bool = True,
        low_priority: bool = False,
        keep: Keep = None,
    ) -> bool:
        """Store the shrunk copy of `source` as `target`. False if that is not possible.

        A copy whose conversion failed lately is not tried again: for `RETRY_FAILED_AFTER_S`
        if the converter gave up on the picture, for `RETRY_NOT_NOW_AFTER_S` if the attempt
        failed for another reason.
        """
        if self.failed_lately(target) or not self.has_room(keep):
            return False
        quality = FULL_QUALITY if full else SMALL_QUALITY
        stored = self._converter.shrink(
            source, target, edge_px, quality, low_priority=low_priority, keep_existing=True
        )
        if not stored:
            soon = stored is Shrunk.NOT_NOW
            self._note_failure(target, RETRY_NOT_NOW_AFTER_S if soon else RETRY_FAILED_AFTER_S)
            return False
        with self._lock:
            if self._total is not None and stored is Shrunk.DONE:  # THERE: counted already
                try:
                    self._total += target.stat().st_size
                except OSError as error:
                    journal.note("image cache", error, missing_ok=True)  # removed again already
        return True

    def failed_lately(self, target: Path) -> bool:
        """Tell whether the conversion into `target` failed and is not due to be tried again."""
        with self._lock:
            retry_at = self._failed.get(target)
            if retry_at is None:
                return False
            if time.monotonic() < retry_at:
                return True
            del self._failed[target]
            return False

    def _note_failure(self, target: Path, retry_after_s: int = RETRY_FAILED_AFTER_S) -> None:
        with self._lock:
            self._failed.pop(target, None)  # noted again: the newest
            if len(self._failed) >= FAILURES_KEPT:
                del self._failed[next(iter(self._failed))]  # the oldest
            self._failed[target] = time.monotonic() + retry_after_s
        journal.log(f"image cache: {target.name} not made, next try in {retry_after_s} s")
