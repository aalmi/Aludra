"""What plugins get to know about the photos, if the user allows it.

A data part whose plugin names `photos` under `uses` gets the list of all photos with
capture time, place and position, never a path, a file name or a picture. The list is
part of what a fetch works from: when it changes, the plugin is fetched again. One that
names `current_photo` gets the photo the display says it is showing, with its main colours.
Another photo causes no fetch. The contract is docs/plugins.md.

The list can be long and is asked for by every such plugin at every fetch, so what was
read about a photo is kept as long as the photo and its caption stay what they are: a new
list costs one look at each file's status, and reading only for photos that are new.
"""

from __future__ import annotations

import threading
from typing import Any

from .. import journal
from ..photos.details import Facts
from ..photos.library import Photo, PhotoList
from ..photos.store import PhotoStore
from ..presence import Presence
from .worker import Inputs

# A plugin gets at most this many photos, in the order of the list (uploaded photos first,
# then the card by path). The display shows no more than these either. 20 000 entries are
# about 2.5 MB as JSON on the way to the data part.
MAX_LISTED = 20_000
PHOTOS, CURRENT_PHOTO = "photos", "current_photo"
Row = tuple[str, Facts]


class Access:
    """What data parts get beyond settings and context. This one has nothing to give."""

    def version(self, allowed: tuple[str, ...]) -> str:
        """Return a text that changes when a fetch with these permissions would see other photos."""
        del allowed
        return ""

    def extras(self, inputs: Inputs) -> dict[str, Any]:
        """Return the keys every request of `fetch` and `search` carries besides the usual."""
        del inputs
        return {PHOTOS: [], CURRENT_PHOTO: None}


class PhotoAccess(Access):
    """Hands the photos of the store to the plugins that may have them."""

    def __init__(self, photos: PhotoStore, presence: Presence) -> None:
        """Create the access. Nothing is read until a plugin asks.

        `presence` knows which photo the display on the device is showing.
        """
        self._photos = photos
        self._presence = presence
        self._lock = threading.Lock()
        self._rows: tuple[str | None, list[Row]] = (None, [])
        self._known: dict[str, Facts] = {}

    def version(self, allowed: tuple[str, ...]) -> str:
        """Return the version of the photo list for a plugin that may read it, else ''."""
        return self._photos.library.state().version if PHOTOS in allowed else ""

    def extras(self, inputs: Inputs) -> dict[str, Any]:
        """Return `photos` and `current_photo`, each empty for a plugin that may not have it."""
        return {
            PHOTOS: self.listing() if PHOTOS in inputs.allowed else [],
            CURRENT_PHOTO: self.current() if CURRENT_PHOTO in inputs.allowed else None,
        }

    def current(self) -> dict[str, Any] | None:
        """Return the photo the display is showing, as far as it said and the photo is there."""
        shown = self._presence.photo
        photo = self._photos.library.find(shown) if shown else None
        return self.described(photo) if photo else None

    def listing(self) -> list[dict[str, Any]]:
        """Return every photo as `{"id", "taken", "place", "lat", "lon"}`.

        Place names are taken as far as they are known now. Nothing is waited for.
        """
        rows = self._current_rows(self._photos.library.state())
        return [self.entry(identifier, facts) for identifier, facts in rows]

    def entry(self, identifier: str, facts: Facts) -> dict[str, Any]:
        """Return one photo in the form plugins get."""
        latitude, longitude = facts.position or (None, None)
        return {
            "id": identifier,
            "taken": facts.taken,
            "place": self._photos.details.place(facts),
            "lat": latitude,
            "lon": longitude,
        }

    def described(self, photo: Photo) -> dict[str, Any] | None:
        """Return one photo with its main colours, as `GET /api/v2/photos/<id>` answers.

        None if the photo is gone.
        """
        try:
            identifier = self._photos.library.photo_id(photo)
        except OSError as error:
            journal.note("photo for plugins", error, missing_ok=True)  # just removed
            return None
        entry = self.entry(identifier, self._photos.details.facts(photo))
        return {**entry, "colors": self._photos.colours(photo)}

    def _current_rows(self, current: PhotoList) -> list[Row]:
        with self._lock:
            if self._rows[0] != current.version:
                if len(current.photos) > MAX_LISTED:
                    count = len(current.photos)
                    journal.log(f"plugins get the first {MAX_LISTED} of {count} photos")
                self._rows = (current.version, self._read(current.photos[:MAX_LISTED]))
            return self._rows[1]

    def _read(self, photos: list[Photo]) -> list[Row]:
        """Return id and facts of the photos. Only photos that are new or changed are read."""
        details = self._photos.details
        known: dict[str, Facts] = {}
        rows = []
        for photo in photos:
            try:
                identifier = self._photos.library.photo_id(photo)
            except OSError as error:
                journal.note("photo list for plugins", error, missing_ok=True)  # just removed
                continue
            key = identifier + details.stamp(photo)
            facts = self._known.get(key) or details.facts(photo)
            known[key] = facts
            rows.append((identifier, facts))
        self._known = known
        return rows
