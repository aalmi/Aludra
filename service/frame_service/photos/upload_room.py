"""Room on the device for uploads that are still arriving.

Every upload is checked against the free space before its body is read. That check alone
lets uploads that arrive at the same time each count the same free space: ten of them, each
fitting on its own, together use up the reserve that is to stay free. So an upload reserves
its length here until it is stored or given up, and the next one is checked against what is
left.

What an upload has written already is counted twice for as long as it runs (it is gone from
the free space and still reserved). That errs towards refusing, and only while several
large files arrive at once.
"""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Iterator
from typing import Callable


class NoRoomError(Exception):
    """The upload would leave less than the reserve free."""


class UploadRoom:
    """Keeps count of the bytes promised to running uploads."""

    def __init__(self, free_bytes: Callable[[], int], free_min_bytes: int) -> None:
        """Create the count. `free_bytes()` gives the free space, `free_min_bytes` stays free."""
        self._free_bytes = free_bytes
        self._free_min_bytes = free_min_bytes
        self._lock = threading.Lock()
        self._reserved = 0

    def available_bytes(self, free_bytes: int | None = None) -> int:
        """Return the length the next upload may have at most, as far as room decides it.

        `free_bytes`: the free space if the caller knows it already (the state reads it
        seldom). Otherwise it is asked for now.
        """
        free = self._free_bytes() if free_bytes is None else free_bytes
        with self._lock:
            return max(0, free - self._free_min_bytes - self._reserved)

    @contextlib.contextmanager
    def reserved(self, length: int) -> Iterator[None]:
        """Keep room for `length` bytes inside the `with` block. NoRoomError if there is none."""
        with self._lock:
            if self._free_bytes() < self._free_min_bytes + self._reserved + length:
                raise NoRoomError
            self._reserved += length
        try:
            yield
        finally:
            with self._lock:
                self._reserved -= length
