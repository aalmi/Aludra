"""Background work under supervision, and the pace of repeated work.

Every background thread of the service is started here. A thread that ends with an
unexpected error is reported and started again, so no background work dies silently.
"""

from __future__ import annotations

import math
import threading
import time
from typing import Callable

from . import journal

RESTART_PAUSE_S = 20.0
RETRY_MAX_S = 20 * 60
MAX_DOUBLINGS = 12
SHORTEST_WAIT_S = 0.2
# The longest one sleep lasts. After it the work looks again and sleeps on. A thread cannot
# wait longer than `threading.TIMEOUT_MAX` (some hundred years, on 32 bit 49 days), and a
# pause may come from outside (a data part, a plugin.json).
LONGEST_WAIT_S = 86400.0


class Supervisor:
    """Starts background threads and restarts those that fail."""

    def __init__(self, restart_pause_s: float = RESTART_PAUSE_S) -> None:
        """Create a supervisor. `restart_pause_s` is the pause before a restart."""
        self._restart_pause_s = restart_pause_s
        self.threads: list[threading.Thread] = []

    def start(self, name: str, work: Callable[[], None]) -> threading.Thread:
        """Run `work` in a daemon thread and keep it running.

        `work` is usually an endless loop. If it returns, there is nothing to do for it
        (for example hardware that does not exist in test mode) and the thread ends.
        """
        thread = threading.Thread(target=self._keep_running, args=(name, work), daemon=True)
        thread.name = name
        self.threads.append(thread)
        thread.start()
        return thread

    def _keep_running(self, name: str, work: Callable[[], None]) -> None:
        while True:
            try:
                work()
            except Exception:  # noqa: BLE001 - the one place that catches everything: log, restart
                journal.trace(f"background work '{name}' failed and is restarted:")
            else:
                return
            time.sleep(self._restart_pause_s)


def retry_pause(base_s: float, failures: int) -> float:
    """Return the pause after the given number of failures in a row: base, doubled each time."""
    doublings = min(max(failures - 1, 0), MAX_DOUBLINGS)
    return min(float(RETRY_MAX_S), base_s * float(2**doublings))


class Pace:
    """When repeated work is due: regularly after success, with growing pauses after failure.

    Only the thread doing the work calls `due`, `succeeded`, `failed` and `sleep`. Other
    threads may call `retry_soon` and `look`.
    """

    def __init__(self, retry_base_s: float, clock: Callable[[], float] = time.monotonic) -> None:
        """Create a pace that is due immediately. `clock` counts seconds (tests set their own)."""
        self._retry_base_s = retry_base_s
        self._clock = clock
        self._next = 0.0
        self.failures = 0
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._wish = ""

    def due(self) -> bool:
        """Tell whether the work should run now."""
        return self._clock() >= self._next

    def succeeded(self, pause_s: float) -> None:
        """Note a success. The work is due again after `pause_s` (`math.inf`: not by itself)."""
        self.failures = 0
        self._next = self._clock() + pause_s

    def failed(self, started: float, latest_s: float | None = None) -> None:
        """Note a failure. The pause grows with every failure in a row.

        The pause counts from `started` (monotonic), so that the time the failed attempt
        took does not stretch the rhythm. `latest_s` limits the pause (seconds from now).
        """
        self.failures += 1
        due = started + retry_pause(self._retry_base_s, self.failures)
        if latest_s is not None:
            due = min(due, self._clock() + latest_s)
        self._next = due

    def postponed(self) -> None:
        """Note that the work could not even be tried (no network). Look again soon.

        Counts as one failure, however long it lasts: looking costs nothing, so the pause
        does not grow, and `retry_soon` ends it.
        """
        self.failures = 1
        self._next = self._clock() + self._retry_base_s

    def seconds_left(self) -> float:
        """Return the seconds until the work is due (`math.inf`: it is not due by itself)."""
        return max(SHORTEST_WAIT_S, self._next - self._clock())

    def retry_soon(self) -> None:
        """From any thread: if the last attempt failed, try again now (the network is back)."""
        self._ask("retry")

    def look(self) -> None:
        """From any thread: end the current sleep. What is due stays as it is."""
        self._wake.set()

    def _ask(self, wish: str) -> None:
        with self._lock:
            self._wish = wish
        self._wake.set()

    def sleep(self, seconds: float) -> None:
        """Wait until the work is due or another thread asks for it earlier.

        `math.inf` waits until another thread asks: an event cannot wait that long by number.
        Any other wait ends after `LONGEST_WAIT_S` at the latest, due or not.
        """
        if not self._wake.wait(None if math.isinf(seconds) else min(seconds, LONGEST_WAIT_S)):
            return
        self._wake.clear()
        with self._lock:
            wish, self._wish = self._wish, ""
        if wish == "retry" and self.failures:
            self.failures = 0
            self._next = 0.0
