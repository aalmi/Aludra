"""Places for connections, so that strangers in the network cannot crowd out the display.

Each connection holds a place while a thread answers it. Who asks is only known once the
head of a request is read (the token of a paired device is in it), so the places are shared
by the address alone:

- The display on the device (loopback) can always get one: `LOCAL_ONLY` places are kept for it.
- One address of the network holds at most `PER_ADDRESS` places, so one device cannot take all.
- A connection that has not sent the complete head of a request yet, waits idle for the
  next one, or belongs to a stranger whose JSON body is still on its way (`bodies.py`), is
  *waiting*. A waiting connection gives up its place when it takes longer than
  `HEAD_S` (a client that sends its head byte by byte is no longer kept for 30 s per byte),
  and the waiting connection of the network that waited longest gives up its place when the
  network has none left. A real client sends its head at once, so it is hardly ever waiting
  when that happens. Strangers that open connections and send nothing only push each other
  out, never a request of a paired device that is being answered (an upload, an event stream).
- A stranger stays *waiting* while it is answered (`answering_stranger`): what it may ask for
  is small (the page and its files, the pairing), and one that asks for the largest file and
  never reads it would otherwise hold its place for every piece of it, a few addresses all
  places of the network. Its answer has `STRANGER_S` as a whole.

A connection that gives up its place is shut down. Its thread then ends at once.
"""

from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass
from typing import Callable

from ..pairing.callers import from_this_machine

TOTAL = 40
LOCAL_ONLY = 12
PER_ADDRESS = 10
HEAD_S = 15.0
# The largest file a stranger can get is a font of less than 1 MB: seconds, even on a weak Wi-Fi.
STRANGER_S = 30.0
SWEEP_S = 1.0


@dataclass
class _Held:
    address: str
    local: bool  # from this machine itself: the display
    waiting_since: float | None  # None: a request is being answered
    limit_s: float  # how long it may wait before it gives up its place


class Slots:
    """The places of the server. `take` and `give_back` around every connection."""

    def __init__(
        self,
        total: int = TOTAL,
        local_only: int = LOCAL_ONLY,
        per_address: int = PER_ADDRESS,
        head_s: float = HEAD_S,
        stranger_s: float = STRANGER_S,
    ) -> None:
        """Create the places. `sweep` ends connections that wait too long."""
        self._total, self._local_only, self._per_address = total, local_only, per_address
        self._head_s, self._stranger_s = head_s, stranger_s
        self.clock: Callable[[], float] = time.monotonic  # replaced in tests
        self._lock = threading.Lock()
        self._held: dict[socket.socket, _Held] = {}

    def take(self, connection: socket.socket, address: str) -> bool:
        """Give a new connection a place, pushing out a waiting one if needed. False: none."""
        local = from_this_machine(address)
        with self._lock:
            victim = None
            if not local:
                same = [held for held in self._held.items() if held[1].address == address]
                if len(same) >= self._per_address:
                    victim = self._longest_waiting(same)
                    if victim is None:
                        return False
            if victim is None and self._full(local):
                victim = self._longest_waiting(
                    [held for held in self._held.items() if not held[1].local]
                )
                if victim is None:
                    return False
            if victim is not None:
                self._push_out(victim)
            self._held[connection] = _Held(address, local, self.clock(), self._head_s)
            return True

    def _full(self, local: bool) -> bool:
        if local:
            return len(self._held) >= self._total
        foreign = sum(1 for held in self._held.values() if not held.local)
        return foreign >= self._total - self._local_only or len(self._held) >= self._total

    @staticmethod
    def _longest_waiting(
        candidates: list[tuple[socket.socket, _Held]],
    ) -> socket.socket | None:
        waiting = [
            (held.waiting_since, connection)
            for connection, held in candidates
            if held.waiting_since is not None
        ]
        return min(waiting, key=lambda entry: entry[0])[1] if waiting else None

    def _push_out(self, connection: socket.socket) -> None:
        """Free the place of a connection and shut it down (called under the lock)."""
        del self._held[connection]
        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            return  # closed already: its thread is ending, the place is free all the same

    def waiting(self, connection: socket.socket) -> None:
        """The connection waits for the head of its next request."""
        with self._lock:
            held = self._held.get(connection)
            if held is not None:
                held.waiting_since, held.limit_s = self.clock(), self._head_s

    def answering(self, connection: socket.socket) -> None:
        """The head of a request is complete: from now on the connection is not pushed out."""
        with self._lock:
            held = self._held.get(connection)
            if held is not None:
                held.waiting_since = None

    def answering_stranger(self, connection: socket.socket) -> None:
        """The request is a stranger's: it can be pushed out until its answer is sent."""
        with self._lock:
            held = self._held.get(connection)
            if held is not None:
                held.waiting_since, held.limit_s = self.clock(), self._stranger_s

    def give_back(self, connection: socket.socket) -> None:
        """Free the place of a connection that ended (nothing if it was pushed out)."""
        with self._lock:
            self._held.pop(connection, None)

    def sweep(self) -> None:
        """Shut down connections that wait longer than they may, forever (background work)."""
        while True:
            time.sleep(SWEEP_S)
            self.sweep_once()

    def sweep_once(self) -> None:
        """Shut down the connections that wait longer than they may (`HEAD_S`, `STRANGER_S`)."""
        now = self.clock()
        with self._lock:
            late = [
                connection
                for connection, held in self._held.items()
                if held.waiting_since is not None and now - held.waiting_since > held.limit_s
            ]
            for connection in late:
                self._push_out(connection)
