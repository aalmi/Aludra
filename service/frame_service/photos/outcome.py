"""How a conversion of a picture ended: done, no picture, or not tried properly."""

from __future__ import annotations

import enum
import os
from pathlib import Path
from typing import BinaryIO

from .. import journal


class Shrunk(enum.Enum):
    """How a conversion ended. True only when the copy is there.

    The two failures differ in what comes next: what is no picture stays none, while a card
    that was pulled, a full temporary directory, a converter that could not be started
    confined or a system that could not be opened for writing say nothing about the picture.
    """

    DONE = "done"
    THERE = "there already"  # another request wrote the same copy first
    NO_PICTURE = "no picture"  # not an image, or the converter gave up on it
    NOT_NOW = "not now"  # the surroundings failed, the same picture may work later

    def __bool__(self) -> bool:
        """Tell whether the copy was written."""
        return self in (Shrunk.DONE, Shrunk.THERE)


def of_failure(source: Path, picture: BinaryIO) -> Shrunk:
    """Tell whose failure a run was that ended badly: the picture's, or its source went away.

    A card pulled while ffmpeg read makes it fail like a damaged picture. Then the open file
    is no longer the one of that name, or cannot be read any more.
    """
    try:
        same = os.path.samestat(source.stat(), os.fstat(picture.fileno()))
        os.pread(picture.fileno(), 1, 0)
    except OSError as error:
        journal.note("converter: the picture is gone", error)
        return Shrunk.NOT_NOW
    return Shrunk.NO_PICTURE if same else Shrunk.NOT_NOW
