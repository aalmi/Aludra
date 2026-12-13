"""The token of the display: how the display on the device proves that it is the display.

The service writes it to a file in /run (memory) that only root and the user of the display
may read. Data parts of plugins run under another user and cannot read it, so a request from
127.0.0.1 alone is not enough. The token stays until the device starts again: a restarted
service keeps it, and the display, which read it once, need not read it again.
"""

from __future__ import annotations

import grp
import os
import re
import secrets
from pathlib import Path

from .. import files, journal

TOKEN_BYTES = 32
FILE_MODE = 0o640
WELL_FORMED = re.compile(r"[A-Za-z0-9_-]{43}")


def _read(path: Path) -> str:
    try:
        text = path.read_text(encoding="ascii").strip()
    except (OSError, ValueError) as error:
        journal.note("read the token of the display", error, missing_ok=True)
        return ""
    return text if WELL_FORMED.fullmatch(text) else ""


def _hand_to(path: Path, group: str) -> None:
    """Let the group of the display read the file (root owns it either way)."""
    try:
        os.chown(path, 0, grp.getgrnam(group).gr_gid)
    except (KeyError, OSError) as error:
        journal.note(f"hand the token of the display to group {group}", error)


def prepare(path: Path, group: str | None) -> str:
    """Return the token of the display. Made at the first start after the device started.

    `group`: the group of the user of the display, None in test mode (no other users there).
    """
    token = _read(path)
    if not token:
        token = secrets.token_urlsafe(TOKEN_BYTES)
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_atomic(path, token + "\n", FILE_MODE)
    if group is not None:
        _hand_to(path, group)
    return token
