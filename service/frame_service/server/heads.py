"""The head of a request, read within a size limit as a whole.

The base class limits one line (64 kB) and the number of header lines (100), not their sum:
a connection that never completes its head could make the service hold 6 MB for it. A browser
sends a few hundred bytes, with the cookies other programs left for the same address a few kB.
"""

from __future__ import annotations

import io

MAX_HEAD_BYTES = 32 * 1024


class HeadTooLargeError(Exception):
    """The head of a request is larger than `MAX_HEAD_BYTES`."""


class HeadReader(io.BufferedIOBase):
    """Hands out the lines of one head from the connection and counts what they take."""

    def __init__(self, connection_file: io.BufferedIOBase, limit: int = MAX_HEAD_BYTES) -> None:
        """Read from `connection_file`, at most `limit` bytes in all."""
        super().__init__()
        self._file = connection_file
        self._left = limit

    def readline(self, size: int | None = -1) -> bytes:
        """Return the next line (at most `size` bytes). HeadTooLargeError beyond the limit."""
        most = self._left + 1
        line = self._file.readline(most if size is None or size < 0 else min(size, most))
        self._left -= len(line)
        if self._left < 0:
            raise HeadTooLargeError
        return line
