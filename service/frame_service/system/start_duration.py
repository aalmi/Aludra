"""How long the last starts took until the first photo showed.

The bar of the start logo fills with the time since the kernel started against this duration
(start_logo.py reads it at boot, before the service runs). The display tells the service which
photo it shows (`POST /api/v2/display`). The first such report of a boot ends the start. Its
time since the kernel started is kept in `start-duration.json` on the data area, the last
KEPT of them. One write per boot. A report that comes later than LATEST_S after the kernel
started is no start of the device (the service or the display started again) and is left out.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .. import files, journal
from ..write_window import WriteWindow

FILE = "start-duration.json"
KEPT = 5
LATEST_S = 120.0


def read(data: Path) -> list[float]:
    """Return the durations kept, oldest first. [] if there are none or the file is damaged."""
    try:
        content = json.loads((data / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    measured = content.get("ready_s") if isinstance(content, dict) else None
    if not isinstance(measured, list):
        return []
    return [float(value) for value in measured if type(value) in (int, float)]


class StartDuration:
    """Notes once per boot when the first photo showed."""

    def __init__(
        self, data: Path, window: WriteWindow, monotonic: Callable[[], float] = time.monotonic
    ) -> None:
        """Keep the durations in the data area `data`. `monotonic` counts from the boot."""
        self._data = data
        self._window = window
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._noted = False

    def note_photo_shown(self) -> None:
        """The display shows a photo: the first time in a start, the start is over."""
        with self._lock:
            if self._noted:
                return
            self._noted = True
        since_boot = self._monotonic()
        if since_boot > LATEST_S:
            return
        kept = [*read(self._data)[-(KEPT - 1) :], round(since_boot, 1)]
        try:
            with self._window:
                files.write_atomic(self._data / FILE, json.dumps({"ready_s": kept}) + "\n")
        except OSError as error:
            journal.note("start duration", error)
            return
        journal.log(f"start duration: first photo {since_boot:.1f} s after the kernel started")
