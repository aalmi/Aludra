"""Place names for the GPS positions of photos (Nominatim, by default the one of OpenStreetMap).

Every region (position rounded to two decimals, about a kilometre) is asked once and then kept
in a file for good: photos taken near each other share one request, and a known region is never
asked again. That the source knows no name for a region (open sea) is kept too, but only for
`NOTHING_FOUND_DAYS`, and only if the source said so: any other answer without a name (an
error page of another service, an outage) is a failure and asked again after the pause.

Only the rounded position leaves the device: 0.01 degrees are about 1.1 km from
north to south and less from east to west (0.7 km at 50 degrees north), coarse enough that no
house or street can be told from it and fine enough for the name of a town (`zoom` 12). The
service learns no more than the key of the cache. The usage policy of the public service
(https://operations.osmfoundation.org/policies/nominatim/, read on 25.11.2026) allows "an
absolute maximum of 1 request per second" and restricts scripts that run for long or at regular
intervals to 4 requests per minute. A frame that reads in a collection of photos is such a
script: it asks three times a minute at most and, of its own caution, a limited number of times
a day. The rest follows on the next days. After a failure the pause grows, so that without
network not every photo fails on its own. The user can switch the lookup off or name another
service (`enabled`, `service`). Names that are known already are shown either way. Until the
user has allowed it, nothing is asked: the first unknown region only marks that a name is
`wanted`, so that the surfaces can ask the user once.

New names are written down together, not one by one: every write opens the write-protected
system. A power cut loses at most the names of the last `SAVE_AFTER_S` seconds, which are then
simply asked again.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlencode

from .. import files, journal, net
from ..supervisor import retry_pause
from ..write_window import WriteWindow
from .place_requests import DailyCount

# Three requests a minute. The policy allows four to scripts that run for long.
REQUEST_SPACING_S = 20.0
# Not a number of the policy: it asks "heavy" users to run their own service, and a frame
# should never come near being one. 300 regions a day are 100 minutes of asking.
MAX_PER_DAY = 300
MAX_WAITING = 200
# With the requests of the day used up, the worker looks this often whether a new day began.
DAY_USED_UP_PAUSE_S = 900.0
# New names are written once this many have come together, or this long after the first of them.
SAVE_EVERY = 25
SAVE_AFTER_S = 600.0
NAME_FIELDS = ("city", "town", "village", "municipality", "county", "state")
# What Nominatim answers (with status 200) where it knows no place.
NOTHING_FOUND = "unable to geocode"
NOTHING_FOUND_DAYS = 30
DAY_S = 86400
NAME_MAX = 80  # as long as a place entered by hand may be
# Times in the file further from 1970 than this are no times (and would not fit a float).
TIME_MAX = 1e12


@dataclass(frozen=True)
class Pace:
    """How fast the source is asked: gap between requests, requests a day, pause after a failure."""

    spacing_s: float = REQUEST_SPACING_S
    per_day: int = MAX_PER_DAY
    retry_base_s: float = 20.0


def _is_name(value: object) -> bool:
    return isinstance(value, str) and bool(_tidy(value))


def _is_time(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return abs(value) < TIME_MAX


def _region(latitude: float, longitude: float) -> tuple[str, tuple[float, float]]:
    """Return the key of the region of a position and the rounded position that stands for it."""
    rounded = f"{latitude:.2f}", f"{longitude:.2f}"
    return ",".join(rounded), (float(rounded[0]), float(rounded[1]))


def _tidy(name: object) -> str:
    """Return a name of the source as one short line without control characters."""
    line = " ".join(str(name).split())
    return "".join(letter for letter in line if letter.isprintable())[:NAME_MAX]


def name_in(answer: object, home_country: str) -> str:
    """Return the place name of an answer of the source, '' if it knows none for the region.

    Raises ValueError for anything else: without an `address` only the one sentence of
    Nominatim counts as "nothing there". Otherwise the error answer of a mistyped service of
    one's own, or of an outage, would stand for the region as "no name".
    """
    address = answer.get("address") if isinstance(answer, dict) else None
    if not isinstance(address, dict):
        said = answer.get("error") if isinstance(answer, dict) else None
        if isinstance(said, str) and said.strip().lower() == NOTHING_FOUND:
            return ""
        raise ValueError("the answer of the place name service holds no address")
    name = _tidy(next((address[field] for field in NAME_FIELDS if address.get(field)), ""))
    if name and address.get("country_code") != home_country and address.get("country"):
        name = f"{name}, {_tidy(address['country'])}"[:NAME_MAX]
    return name


class PlaceNames:
    """Cache of place names with a background worker (`run`) that fills it."""

    def __init__(  # noqa: PLR0913, PLR0917 - the worker needs all of its surroundings once
        self,
        store: Path,
        count_store: Path,
        window: WriteWindow,
        source: str,
        pace: Pace,
        locale: Callable[[], tuple[str, str]],
    ) -> None:
        """Create the cache. `locale()` gives language and home country (lower case).

        `source` is the service that is asked unless the user names another one,
        `count_store` the file that holds how many requests went out today.
        """
        self._store = store
        self._window = window
        self._source = source
        self._pace = pace
        self._locale = locale
        self._count = DailyCount(count_store, window, pace.per_day)
        # Whether the device has a way into the network. Without one nothing is asked, and
        # nothing reported: right after switching on that is the normal case, not an error.
        self.online: Callable[[], bool] = lambda: True
        # What the user chose: whether unknown regions are asked, and where ('': at `source`).
        self.enabled = True
        self.service = ""
        # A name of an unknown region was asked for while the lookup was off.
        self.wanted = False
        self.wanted_changed: Callable[[], None] = lambda: None
        self._condition = threading.Condition()
        self._names: dict[str, str] | None = None
        self._nothing: dict[str, float] = {}  # region: when the source knew no name (Unix time)
        self._waiting: dict[str, tuple[float, float]] = {}
        self._paused_until = 0.0
        self._next_request_at = 0.0
        self._unsaved = 0
        self._unsaved_since = 0.0
        self._saving = threading.Lock()  # an older snapshot never replaces a newer one

    def name_for(self, latitude: float, longitude: float, wait_s: float = 0.0) -> str:
        """Return the place name of a position from the cache, or '' if it is unknown.

        An unknown region is queued for the worker. `wait_s` seconds are waited for its answer
        if it can come that soon (the region is the next one and a request is due by then).
        Otherwise the name is simply there one of the next times.
        """
        key, region = _region(latitude, longitude)
        deadline = time.monotonic() + wait_s
        with self._condition:
            if self._known(key) is None and not self.enabled:
                self._note_wanted()
            while (name := self._known(key)) is None:
                if self._resting() or not self._enqueue(key, region):
                    return ""
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not self._is_next(key, deadline):
                    return ""
                self._condition.wait(remaining)
            return name

    def _note_wanted(self) -> None:
        if not self.wanted:
            self.wanted = True
            self.wanted_changed()

    def _loaded(self) -> dict[str, str]:
        """Return the names of the file. A number in it is the time nothing was found.

        An empty name is dropped: files of earlier versions kept every answer without an
        address that way, for good. Such a region is asked once more.
        """
        if self._names is None:
            stored = files.read_json_object(self._store)
            self._names = {key: _tidy(value) for key, value in stored.items() if _is_name(value)}
            self._nothing = {key: value for key, value in stored.items() if _is_time(value)}
        return self._names

    def _known(self, key: str) -> str | None:
        """Return the name of a region, '' if the source knew none lately, None if unknown."""
        names = self._loaded()
        if key in names:
            return names[key]
        age_s = time.time() - self._nothing.get(key, -TIME_MAX)
        # a clock set back makes the note one of the future: asked again, like an old one
        return "" if 0 <= age_s < NOTHING_FOUND_DAYS * DAY_S else None

    def _resting(self) -> bool:
        """Tell whether nothing is asked at the moment (switched off, pause, no network)."""
        paused = time.monotonic() < self._paused_until
        return not self.enabled or paused or not self.online()

    def _is_next(self, key: str, deadline: float) -> bool:
        return next(iter(self._waiting)) == key and self._next_request_at <= deadline

    def _enqueue(self, key: str, region: tuple[float, float]) -> bool:
        if key not in self._waiting:
            if len(self._waiting) >= MAX_WAITING:
                return False
            self._waiting[key] = region
            self._condition.notify_all()
        return True

    def resume(self) -> None:
        """End the pause after a failure (the network is back)."""
        with self._condition:
            self._paused_until = 0.0

    def close(self) -> None:
        """Write down the new names and how many requests went out today (the service stops)."""
        self._save_if_due(at_once=True)
        self._count.save()

    def _ask(self, latitude: float, longitude: float) -> str:
        language, home_country = self._locale()
        query = {"format": "jsonv2", "zoom": 12, "addressdetails": 1, "accept-language": language}
        position = urlencode({**query, "lat": latitude, "lon": longitude})
        url = f"{self.service or self._source}?{position}"
        return name_in(net.get_json(url, limit_bytes=100_000, timeout_s=8), home_country)

    def run(self) -> None:
        """Answer the queued regions one by one, forever (background work)."""
        failures = 0
        while True:
            self._save_if_due()
            with self._condition:
                if not self._waiting:
                    self._condition.wait(self._save_due_in())
                    continue
                key, (latitude, longitude) = next(iter(self._waiting.items()))
            time.sleep(max(0.0, self._next_request_at - time.monotonic()))
            if not self.enabled or self._count.used_up():
                self._rest(DAY_USED_UP_PAUSE_S if self.enabled else 0.0)
                continue
            self._next_request_at = time.monotonic() + self._pace.spacing_s
            self._count.add()
            try:
                name: str | None = self._ask(latitude, longitude)
                failures = 0
            except net.FETCH_ERRORS as error:
                journal.note("place name", error)
                name = None
                failures += 1
            self._record(key, name, failures)

    def _rest(self, pause_s: float) -> None:
        """Drop the queue (the photos ask again later) and ask nothing for `pause_s` seconds."""
        with self._condition:
            self._waiting.clear()
            self._paused_until = time.monotonic() + pause_s
            self._condition.notify_all()

    def _record(self, key: str, name: str | None, failures: int) -> None:
        if name is None:
            self._rest(retry_pause(self._pace.retry_base_s, failures))
            return
        with self._condition:
            names = self._loaded()
            self._waiting.pop(key, None)
            if name:
                names[key] = name
                self._nothing.pop(key, None)
            else:
                self._nothing[key] = time.time()
            if not self._unsaved:
                self._unsaved_since = time.monotonic()
            self._unsaved += 1
            self._condition.notify_all()

    def _save_due_in(self) -> float | None:
        """Return the seconds until the new names are due to be written (None: none are new)."""
        if not self._unsaved:
            return None
        return max(0.0, self._unsaved_since + SAVE_AFTER_S - time.monotonic())

    def _save_if_due(self, *, at_once: bool = False) -> None:
        with self._saving:
            with self._condition:
                due_in = self._save_due_in()
                if due_in is None or not (at_once or due_in == 0 or self._unsaved >= SAVE_EVERY):
                    return
                taken, self._unsaved = self._unsaved, 0
                snapshot = {**self._nothing, **self._loaded()}
            try:
                with self._window:
                    self._store.parent.mkdir(parents=True, exist_ok=True)
                    files.write_atomic(self._store, json.dumps(snapshot, ensure_ascii=False))
            except OSError as error:
                journal.note("store place names", error)  # valid until the restart anyway
                with self._condition:
                    # Still to be written: after the usual time again, and when the service ends.
                    self._unsaved += min(taken, SAVE_EVERY - 1)
                    self._unsaved_since = time.monotonic()
