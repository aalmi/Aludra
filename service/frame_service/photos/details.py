"""What is known about a photo: when and where it was taken.

Uploaded photos have a metadata file (shrinking removes the capture data, so they are
saved before, and a caption entered by hand is stored there too). Photos on the card are
read from their EXIF data. A caption entered by hand takes precedence over the capture data.
"""

from __future__ import annotations

import datetime
import math
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import files
from . import dimensions
from .calendar_day import calendar_day
from .exif import is_turned, read_exif
from .library import INTERNAL, Photo
from .places import PlaceNames

MAX_CACHED = 5000
PLACE_WAIT_S = 1.8
LATITUDE_MAX, LONGITUDE_MAX = 90, 180


@dataclass(frozen=True)
class Caption:
    """Date, time and place of a photo. Each part may be unknown."""

    manual_date: datetime.date | None
    taken: time.struct_time | None  # only without a manual date
    place: str

    def moment(self) -> int | None:
        """Return the capture time in Unix seconds, or None if it is unknown.

        A date entered by hand is a day without a time of day: noon keeps it on that day
        everywhere.
        """
        taken = self.taken
        if self.manual_date:
            taken = time.strptime(f"{self.manual_date.isoformat()} 12", "%Y-%m-%d %H")
        return int(time.mktime(taken)) if taken else None

    def day(self) -> str | None:
        """Return the calendar day of the capture as recorded (`YYYY-MM-DD`), or None.

        The day entered by hand, or the day the camera wrote with its local time. A surface
        that works it out from `moment()` with another offset (a page in another time zone, or
        in winter for a photo of the summer) may land on the day before or after.
        """
        if self.manual_date:
            return self.manual_date.isoformat()
        return time.strftime("%Y-%m-%d", self.taken) if self.taken else None


@dataclass(frozen=True)
class Facts:
    """A photo as others than the slideshow may know it: when, where, and never which file.

    `place` is the place entered by hand ('' if none). The name of the position is looked
    up when it is asked for (`PhotoDetails.place`), because it may become known later.
    """

    taken: int | None
    place: str
    position: tuple[float, float] | None


class PhotoDetails:
    """Reads and caches the raw data per photo and turns it into captions."""

    def __init__(self, metadata: Path, places: PlaceNames) -> None:
        """Create the reader. `metadata` holds the files of the uploaded photos."""
        self._metadata = metadata
        self._places = places
        self._lock = threading.Lock()
        self._cache: dict[str, dict[str, Any]] = {}
        # counts every clearing, so that a value read at the same time does not get back in
        self._generation = 0

    def clear(self) -> None:
        """Forget everything read so far (photos were added, removed or captioned)."""
        with self._lock:
            self._cache.clear()
            self._generation += 1

    def raw(self, photo: Photo) -> dict[str, Any]:
        """Return the raw data of a photo: `taken`, `lat`, `lon`, `place`, `date`."""
        kind, path = photo
        with self._lock:
            cached, generation = self._cache.get(path), self._generation
        if cached is not None:
            return cached
        found: dict[str, Any] = {}
        if kind == INTERNAL:
            found = files.read_json_object(self._metadata / (Path(path).name + ".json"))
        else:
            found = read_exif(Path(path))
        with self._lock:
            if generation == self._generation:
                if len(self._cache) > MAX_CACHED:
                    self._cache.clear()
                self._cache[path] = found
        return found

    def caption(self, photo: Photo, wait_s: float = PLACE_WAIT_S) -> Caption:
        """Return date, time and place of a photo.

        The place name of a GPS position may still be unknown. `wait_s` seconds are waited
        for it, a later call then has it.
        """
        raw = self.raw(photo)
        manual_date = _manual_date(raw)
        taken = None if manual_date else _taken(raw)
        place = str(raw["place"]) if raw.get("place") else ""
        position = _position(raw)
        if not place and position:
            place = self._places.name_for(*position, wait_s)
        return Caption(manual_date, taken, place)

    def stamp(self, photo: Photo) -> str:
        """Return a text that changes whenever the caption of a photo may have changed.

        The id of a photo changes with its file. The caption of an uploaded photo lives in
        a file of its own, and this is the state of that file ('' if there is none).
        """
        if photo[0] != INTERNAL:
            return ""
        try:
            status = (self._metadata / (Path(photo[1]).name + ".json")).stat()
        except OSError:
            return ""  # no capture data and no caption
        return f"-{status.st_mtime_ns}-{status.st_size}"

    def facts(self, photo: Photo) -> Facts:
        """Return capture time, place entered by hand and position of a photo."""
        raw = self.raw(photo)
        manual_date = _manual_date(raw)
        caption = Caption(manual_date, None if manual_date else _taken(raw), "")
        place = str(raw["place"]) if raw.get("place") else ""
        return Facts(caption.moment(), place, _position(raw))

    def place(self, facts: Facts) -> str | None:
        """Return the place of a photo as far as it is known now. Nothing is waited for."""
        if facts.place or not facts.position:
            return facts.place or None
        return self._places.name_for(*facts.position, 0) or None

    def size(self, photo: Photo) -> tuple[int, int] | None:
        """Return width and height of the upright picture, or None if they cannot be read."""
        path = Path(photo[1])
        size = dimensions.image_size(path)
        if size and path.suffix.lower() in (".jpg", ".jpeg") and is_turned(path):
            return size[1], size[0]
        return size


def _position(raw: dict[str, Any]) -> tuple[float, float] | None:
    try:
        latitude, longitude = float(raw["lat"]), float(raw["lon"])
    except (KeyError, ValueError, TypeError):
        return None  # position missing, incomplete or not a number: a photo without one
    inside = abs(latitude) <= LATITUDE_MAX and abs(longitude) <= LONGITUDE_MAX
    return (latitude, longitude) if math.isfinite(latitude + longitude) and inside else None


def _manual_date(raw: dict[str, Any]) -> datetime.date | None:
    # None (no date, or a metadata file edited by hand): the capture time counts
    return calendar_day(raw.get("date"))


def _taken(raw: dict[str, Any]) -> time.struct_time | None:
    if not raw.get("taken"):
        return None
    try:
        return time.strptime(str(raw["taken"]), "%Y:%m:%d %H:%M")
    except ValueError:
        return None  # impossible capture time of the camera (month 13): a photo without a date
