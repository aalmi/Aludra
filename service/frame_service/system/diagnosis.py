"""The diagnosis report as something a surface starts and then watches.

Writing the report takes up to two minutes. API version 2 does not keep a request open
that long: it starts the report here and shows in the state how far it is.
"""

from __future__ import annotations

import threading
from typing import Callable

from .. import journal

RUNNING, WRITTEN, FAILED = "running", "written", "failed"


class DiagnosisReport:
    """Writes the report in the background, one at a time, and knows how the last one ended."""

    def __init__(self, write: Callable[[], bool]) -> None:
        """Create the control. `write()` writes the report and tells whether that worked."""
        self._write = write
        self._lock = threading.Lock()
        self._status: str | None = None
        self.changed: Callable[[], None] = lambda: None

    @property
    def status(self) -> str | None:
        """Return `running`, `written`, `failed`, or None if no report was asked for yet."""
        return self._status

    def start(self) -> None:
        """Begin writing a report. Does nothing while one is being written."""
        with self._lock:
            if self._status == RUNNING:
                return
            self._status = RUNNING
        threading.Thread(target=self._run, name="diagnosis report", daemon=True).start()

    def _run(self) -> None:
        try:
            worked = self._write()
        except Exception:  # noqa: BLE001 - whatever goes wrong, the surface must not wait forever
            journal.trace("error while writing the diagnosis report")
            worked = False
        self._status = WRITTEN if worked else FAILED
        self.changed()
