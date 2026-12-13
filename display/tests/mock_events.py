"""The event stream of the mock service: `GET /api/v2/events` as the contract describes it."""

from __future__ import annotations

import io
import threading
from typing import Callable

KEEP_ALIVE_S = 1.0


class EventLog:
    """What happened in the mock, for the streams that are open."""

    def __init__(self) -> None:
        """Start without events."""
        self._condition = threading.Condition()
        self._events: list[bytes] = []

    def publish(self, name: str, data: str) -> None:
        """Tell every open stream about an event."""
        with self._condition:
            self._events.append(f"event: {name}\ndata: {data}\n\n".encode())
            self._condition.notify_all()

    def _after(self, seen: int) -> tuple[int, bytes]:
        with self._condition:
            if len(self._events) == seen:
                self._condition.wait(KEEP_ALIVE_S)
            return len(self._events), b"".join(self._events[seen:])

    def stream(self, peer: io.BufferedIOBase, gone: Callable[[], bool]) -> None:
        """Write the events from now on to `peer` until it hangs up or `gone()` says stop."""
        seen = len(self._events)
        while not gone():
            seen, text = self._after(seen)
            try:
                peer.write(text or b": ready\n\n")
                peer.flush()
            except OSError:
                return
