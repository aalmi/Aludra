"""Keeps the requests to an operator below the hourly limit of its terms (`hourly_limit`).

Today only tagesschau.de names one: 60 requests per hour, of which the catalog grants 50.

The times of the requests of the last hour are written down in `files_dir`, at every request:
a run that fails or is cut off counts as well. The folder is empty after a restart of the
device, so the first run after it is not counted against the hour before. The distance between
`hourly_limit` and the limit of the terms leaves room for exactly that.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import pictures

HOUR_S = 3600


def file_name(operator: str) -> str:
    """Return the name of the file the requests to an operator are written down in."""
    return f"{operator}-requests.json"


class Budget:
    """The requests to one operator in the last hour. `take` grants one more or refuses it."""

    def __init__(self, directory: Path, now: int, operator: str, per_hour: int) -> None:
        """Read what earlier runs wrote down and forget what is older than an hour."""
        self._file = directory / file_name(operator)
        self._operator = operator
        self._per_hour = per_hour
        # A time ahead of now stems from a clock that was set back since: it counts for an hour
        # from now on, as nobody knows how long ago it really was.
        self._times = sorted(
            min(asked, now) for asked in _stored(self._file) if now - asked < HOUR_S
        )[-per_hour:]

    def take(self, now: int) -> bool:
        """Note a request at `now` and return True, or return False if the hour is used up."""
        if len(self._times) >= self._per_hour:
            return False
        try:
            pictures.write_atomically(self._file, json.dumps([*self._times, now]).encode())
        except OSError as error:
            # Not noted, not asked: the next run could not count it. The feeds go on without.
            print(f"news: request to {self._operator} not noted, so not made: {error}")
            return False
        self._times.append(now)
        return True

    def wait_s(self, now: int) -> int:
        """Return the seconds until the next request is free again (0: one is free now)."""
        if len(self._times) < self._per_hour:
            return 0
        return max(1, self._times[0] + HOUR_S - now)


def _stored(file: Path) -> list[int]:
    """Return the times in the file. A missing or unusable file counts as no request."""
    try:
        times = json.loads(file.read_bytes())
    except (OSError, ValueError):
        # Handled: the file is written completely or not at all, so this is the first run after
        # a restart (or a file somebody else put there).
        return []
    if not isinstance(times, list):
        return []
    return [asked for asked in times if isinstance(asked, int) and not isinstance(asked, bool)]
