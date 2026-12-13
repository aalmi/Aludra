"""Remembers the pictures that arrived but may not be stored, so that no run asks for them again.

A picture that is no JPEG, PNG or WebP, has an edge beyond the limit or is larger than a
picture may be would otherwise be downloaded at every run, as nothing of it is stored. The
names of such pictures are written down in `files_dir`, with the time of the refusal: one that
was no picture is asked for again after some hours (the source may have repaired it), one that
was too large never, as long as an item names it. The folder is empty after a restart of the
device, so the list begins anew then.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from pathlib import Path

FILE_NAME = "refused-pictures.json"
RETRY_AFTER_S = 6 * 3600
FOR_GOOD = 0  # in place of the time of a refusal that stays


class Refused:
    """The pictures refused lately, by the name they would be stored under."""

    def __init__(self, directory: Path, wanted: Collection[str], now: int) -> None:
        """Read what earlier runs wrote down. Forget what is due again or no longer `wanted`."""
        self._file = directory / FILE_NAME
        stored = _stored(self._file)
        # A time ahead of now stems from a clock that was set back since: it counts from now.
        self._times = {
            name: min(at, now)
            for name, at in stored.items()
            if name in wanted and (at == FOR_GOOD or now - at < RETRY_AFTER_S)
        }
        self._changed = self._times != stored

    def __contains__(self, name: object) -> bool:
        """Tell whether the picture of this name is not to be asked for."""
        return name in self._times

    def note(self, name: str, now: int, for_good: bool = False) -> None:
        """Write down that the picture of this name was refused at `now`."""
        self._times[name] = FOR_GOOD if for_good else now
        self._changed = True

    def unsaved(self) -> bytes | None:
        """Return the list as it is to be stored, None if it is as the file has it."""
        return json.dumps(self._times).encode() if self._changed else None


def _stored(file: Path) -> dict[str, int]:
    """Return the list an earlier run wrote down. An unreadable one counts as empty."""
    try:
        times = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}  # no list yet, or a damaged one: the pictures are asked for once more
    if not isinstance(times, dict):
        return {}
    return {
        name: at
        for name, at in times.items()
        if isinstance(at, int) and not isinstance(at, bool) and at >= 0
    }
