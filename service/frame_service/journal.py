"""Lines for the system journal.

The journal of the device lives in memory and is small, and some places run in loops: an
error that the caller carries on after is written at most once a minute per place.

Much of what is written comes from outside: the error text of a data part, a host name it
asked for, a file name. A line is therefore written without control characters (`plain`): a
line break in such a text would begin a line of its own in the journal, which could say
anything, and an escape sequence would reach the terminal of whoever reads it.
"""

from __future__ import annotations

import re
import threading
import time
import traceback

QUIET_S = 60.0
MAX_LINE = 300
_last_note: dict[str, float] = {}
_lock = threading.Lock()
# C0 and C1 control characters, DEL, the line and paragraph separators, and the marks that
# turn the direction of the text after them around.
NOT_PLAIN = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def plain(text: str) -> str:
    """Return a text as one harmless line: every control character becomes a space."""
    return NOT_PLAIN.sub(" ", text)


def log(message: str) -> None:
    """Write one line to the journal. Control characters in it are written as spaces."""
    print(plain(message), flush=True)


def note(where: str, error: BaseException, missing_ok: bool = False) -> None:
    """Report an error after which the caller carries on with a substitute value.

    `missing_ok`: a missing file is the normal case at this place and is not reported.
    """
    if missing_ok and isinstance(error, FileNotFoundError):
        return
    now = time.monotonic()
    with _lock:
        if now - _last_note.get(where, -QUIET_S) < QUIET_S:
            return
        _last_note[where] = now
    log(f"{where}: {type(error).__name__}: {error}"[:MAX_LINE])


def trace(what: str) -> None:
    """Report the exception being handled with a short traceback (unexpected errors only)."""
    # The lines of the traceback stay lines. Each of them is written as `log` writes one.
    lines = traceback.format_exc(limit=4).splitlines()
    print("\n".join(plain(line) for line in (what, *lines)), flush=True)
