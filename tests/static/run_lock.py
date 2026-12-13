"""One heavy check at a time on this machine.

Several working copies (one per agent or branch) may start `./check` at once. Their test jobs,
browsers and containers then share the same cores and slow each other down so much that tests
with time limits start to fail. A lock file outside the working copies lets the runs take turns.
Inside one run the jobs still run side by side.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Callable

LOCK_NAME = "aludra-check.lock"
"""Name of the lock file in the temporary directory every working copy shares."""


def lock_path() -> Path:
    """Return the lock file. `ALUDRA_CHECK_LOCK` names another one (tests)."""
    return Path(os.environ.get("ALUDRA_CHECK_LOCK", Path(tempfile.gettempdir()) / LOCK_NAME))


def _try_lock(handle: IO[str]) -> bool:
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


@contextlib.contextmanager
def one_at_a_time(say: Callable[[str], None] = print) -> Iterator[None]:
    """Hold the lock while the body runs. Wait for another run first, telling so once."""
    path = lock_path()
    with path.open("a+", encoding="utf-8") as handle:
        if not _try_lock(handle):
            say(f"waiting for another ./check on this machine to finish ({path})")
            started = time.monotonic()
            fcntl.flock(handle, fcntl.LOCK_EX)
            say(f"... went on after {time.monotonic() - started:.0f} s")
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
