"""Opens the write-protected system for the duration of a write and closes it again.

The root file system of the device is mounted read-only so that a power cut cannot damage
it. Settings, uploaded photos and the image cache live on it all the same. Whoever writes
them does so inside `with window:`.
"""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
from types import TracebackType

from . import journal

LINGER_S = 4.0
RETRY_S = 20.0
MOUNT_TIMEOUT_S = 60
MIN_FSTAB_FIELDS = 4


def root_is_protected(fstab: Path) -> bool:
    """Tell whether the file system table mounts the root read-only."""
    protected = False
    try:
        lines = fstab.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as error:
        journal.note("write window: read fstab", error)
        return False
    for line in lines:
        fields = line.split()
        is_entry = len(fields) >= MIN_FSTAB_FIELDS and not line.lstrip().startswith("#")
        if is_entry and fields[1] == "/":
            protected = "ro" in fields[3].split(",")
    return protected


def window_needed(fstab: Path, data: Path, root: Path = Path("/")) -> bool:
    """Tell whether writing into the data area means opening the root first.

    Only where the data area is a folder of the write-protected root, as on the devices with
    one system partition. Where it is a partition of its own (`data` beside the sealed system,
    docs/updates.md), it is writable as it is, and the sealed root cannot be opened at all.
    """
    if not root_is_protected(fstab):
        return False
    try:
        return data.stat().st_dev == root.stat().st_dev
    except OSError as error:
        journal.note("write window: compare data area and root", error)
        return True


class WriteWindow:
    """Context manager around every write to the system. May be nested and shared by threads.

    Where the system is writable anyway (development, USB stick) it does nothing. After the
    last writer has left, the system stays open for a few seconds: writes often come in
    bursts, and every remount starts a process.
    """

    def __init__(self, active: bool) -> None:
        """Create the window. `active` says whether the root is mounted read-only."""
        self.active = active
        self._lock = threading.Lock()
        self._open_count = 0
        self._timer: threading.Timer | None = None
        self._failure_reported = False

    def __enter__(self) -> WriteWindow:
        """Make the system writable if it is not."""
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            # The real state is checked on every entry, also when a window is already open:
            # if someone else has closed the system meanwhile (a failed update), it opens again.
            if self.active and self._read_only():
                opened = self._mount("rw")
                if not opened and not self._failure_reported:
                    journal.log("write window: the system could not be opened for writing")
                self._failure_reported = not opened
            self._open_count += 1
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Leave the window. The system closes a few seconds after the last writer."""
        with self._lock:
            self._open_count -= 1
            if self._open_count == 0 and self.active:
                self._schedule(LINGER_S)

    @staticmethod
    def _read_only() -> bool:
        try:
            return bool(os.statvfs("/").f_flag & os.ST_RDONLY)
        except OSError:
            return True

    @staticmethod
    def _mount(mode: str) -> bool:
        command = ["mount", "-o", f"remount,{mode}", "/"]
        try:
            done = subprocess.run(
                command, capture_output=True, timeout=MOUNT_TIMEOUT_S, check=False
            )
        except (OSError, subprocess.SubprocessError) as error:
            journal.note("write window: mount", error)
            return False
        return done.returncode == 0

    def close_now(self) -> None:
        """Close the system without lingering, unless someone is writing (the service stops).

        The timer that closes it a few seconds after the last writer dies with the process.
        Without this call the system would stay writable after a write just before the end.
        """
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
        if self.active:
            self._close()

    def _schedule(self, seconds: float) -> None:
        self._timer = threading.Timer(seconds, self._close)
        self._timer.daemon = True
        self._timer.start()

    def _close(self) -> None:
        with self._lock:
            if self._open_count or self._read_only():
                return
            os.sync()
            if not self._mount("ro"):
                self._schedule(RETRY_S)  # a file is still open: try again later
