"""Event streams (Server-Sent Events): the service tells a surface at once what happened.

A stream only ever writes: an event when there is one, otherwise a sign of life every 25
seconds. The time limit of the connection therefore only strikes when the peer stops
taking data, and that ends the stream.
"""

from __future__ import annotations

import select
import socket
import threading
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

from .. import journal

if TYPE_CHECKING:
    from .http import Request

MAX_LISTENERS = 8
# Kept for the display on the device, beyond MAX_LISTENERS: open tabs of browsers must not
# take its stream away, and the question "switch off?" comes through the stream alone. Two,
# because a stream it gave up as silent may hold its place until the connection times out.
DISPLAY_LISTENERS = 2
KEEP_ALIVE_S = 25
# How long data sent to a listener may stay unconfirmed before the connection counts as broken.
# A phone that left the Wi-Fi or fell asleep confirms nothing. Without this limit its stream
# would hold one of the places until TCP gives up by itself, about a quarter of an hour.
# Longer than the sign of life is apart, so that a short gap in the Wi-Fi ends nothing.
PEER_SILENT_MS = 60_000
BACKLOG = 16
TOO_MANY = "Zu viele offene Verbindungen zum Gerät."


@dataclass(frozen=True)
class _Stream:
    display: bool  # the display on the device asked: it holds one of its own places
    device: str  # the id of the paired device that asked, '' for the display


def _shut_down(connection: socket.socket) -> None:
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        return  # closed already: the stream is ending by itself


def _hung_up(connection: socket.socket) -> bool:
    """Tell whether the peer of a stream has closed its side (nothing is read or waited for).

    A stream only writes, and a write to a peer that closed properly still succeeds once:
    without this look its place would stay taken until the second sign of life after it.
    """
    try:
        if not select.select([connection], [], [], 0)[0]:
            return False
        return connection.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True  # reset or closed on this side already


class EventHub:
    """Hands every event to every open stream, in the order they were published.

    A listener that was busy while several events arrived gets all of them (the last 16
    at most): the press of the power button must not be lost because the state changed
    in the same moment. Events before a stream was opened are not delivered.
    """

    def __init__(self, keep_alive: bytes, keep_alive_s: float = KEEP_ALIVE_S) -> None:
        """Create a hub whose streams send `keep_alive` when nothing happens."""
        self._condition = threading.Condition()
        self._published = 0
        self._recent: deque[tuple[int, bytes]] = deque(maxlen=BACKLOG)
        self._keep_alive = keep_alive
        self._keep_alive_s = keep_alive_s
        self._count_lock = threading.Lock()
        self._open: dict[socket.socket, _Stream] = {}  # the streams that hold a place

    @property
    def listeners(self) -> int:
        """Return how many streams are open."""
        with self._count_lock:
            return len(self._open)

    def _take(self, connection: socket.socket, stream: _Stream) -> bool:
        """Give a new stream a place of its kind. False if all of them are taken.

        Before that, the streams whose peer has closed give up theirs: a page that is loaded
        again closes its stream and opens a new one, and nine of those in a row must not
        find every place taken by streams nobody listens to.
        """
        with self._count_lock:
            gone = [held for held in self._open if _hung_up(held)]
            for held in gone:
                del self._open[held]
            same = sum(1 for held in self._open.values() if held.display == stream.display)
            taken = same < (DISPLAY_LISTENERS if stream.display else MAX_LISTENERS)
            if taken:
                self._open[connection] = stream
        self._end(gone)
        return taken

    def _end(self, connections: list[socket.socket]) -> None:
        """Shut streams down and wake them, so that their threads end now."""
        for connection in connections:
            _shut_down(connection)
        if connections:
            with self._condition:
                self._condition.notify_all()  # each stream writes now, the ended ones notice

    def end_streams_of(self, device: str) -> None:
        """End the open streams of a paired device (it was forgotten: it may hear no more)."""
        with self._count_lock:
            gone = [held for held, stream in self._open.items() if stream.device == device]
        self._end(gone)

    def publish(self, text: str) -> None:
        """Send an event (the complete text of one SSE message) to all streams."""
        with self._condition:
            self._published += 1
            self._recent.append((self._published, text.encode("utf-8")))
            self._condition.notify_all()

    @staticmethod
    def _bound_silence(connection: socket.socket) -> None:
        """Let the system end a stream whose peer confirms nothing for PEER_SILENT_MS (Linux)."""
        option = getattr(socket, "TCP_USER_TIMEOUT", None)
        if option is None:
            return  # macOS (development): the stream ends when TCP gives up
        try:
            connection.setsockopt(socket.IPPROTO_TCP, option, PEER_SILENT_MS)
        except OSError as error:
            journal.note("event stream", error)

    def _begin(self, request: Request) -> None:
        """Send the head of the answer. The stream itself follows."""
        request.answered = True
        request.send_response(200)
        request.send_header("Content-Type", "text/event-stream")
        request.send_header("Cache-Control", "no-store")
        request.send_header("Connection", "close")
        request.end_headers()
        self._bound_silence(request.connection)

    def _next(self, seen: int, idle: Callable[[], None]) -> tuple[int, bytes]:
        """Wait for events after number `seen`. Return the newest number and what to write."""
        with self._condition:
            if self._published == seen:
                self._condition.wait(timeout=self._keep_alive_s)
            newest = self._published
            missed = [text for number, text in self._recent if number > seen]
        if not missed:
            idle()
            return seen, self._keep_alive
        return newest, b"".join(missed)

    def stream(
        self,
        request: Request,
        idle: Callable[[], None] = lambda: None,
        display: bool = False,
        device: str = "",
    ) -> None:
        """Serve a stream on this request until the peer is gone. 503 if all slots are taken.

        `idle()` is called before every sign of life (a chance to publish what is pending).
        `display`: the display on the device asks. It has slots of its own. `device`: the id
        of the paired device that asks, so that its stream ends when it is forgotten.
        """
        request.close_connection = True
        # Counted before the stream is open: an event published while the head is sent is not lost.
        with self._condition:
            seen = self._published
        if not self._take(request.connection, _Stream(display, device)):
            request.send_error_json(503, "too_many_streams", TOO_MANY)
            return
        try:
            self._begin(request)
            while True:
                seen, text = self._next(seen, idle)
                request.wfile.write(text)
                request.wfile.flush()
        except OSError:
            return  # the peer has gone: the stream is over
        finally:
            with self._count_lock:
                self._open.pop(request.connection, None)  # gone already if its peer hung up
