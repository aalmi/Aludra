"""Carries the bytes between a data part and the connections the broker opened for it.

A data part never holds a socket of the network itself. A TCP socket handed over would keep
the network namespace of the service, whatever namespace the data part sits in: with
`connect(AF_UNSPEC)` it could be cut loose and connected again, to the API of the frame on
this machine or to the router, and nothing of that needs any right. So the socket stays in
the service. The data part gets one end of a pair of Unix sockets, which leads nowhere but
to the other end, and the relay moves the bytes between that end and the source. It does not
read them: TLS runs from the data part to the source as before.

One thread per run carries all its connections. It starts with the first connection, so a
data part that needs no network costs nothing. A direction that cannot get rid of its bytes
is not read further (at most `CHUNK_BYTES` wait per direction), so a data part that does not
read slows its source down instead of filling the memory of the service.
"""

from __future__ import annotations

import selectors
import socket
import threading

CHUNK_BYTES = 65536
INNER, OUTER = 0, 1  # the end towards the data part, the socket to the source
READ, WRITE = selectors.EVENT_READ, selectors.EVENT_WRITE


class _Link:
    """One connection of a data part: the service's end of the pair and the socket to the source."""

    def __init__(self, inner: socket.socket, outer: socket.socket) -> None:
        self.ends = (inner, outer)
        self.waiting = [b"", b""]  # bytes not yet written to this end
        self.reading = [True, True]  # this end has not said yet that it sends no more
        self.told = [False, False]  # this end was told that the other one sends no more
        self.watched = [0, 0]  # the events the selector looks for at this end

    def wanted(self, end: int) -> int:
        """Return the events worth waiting for at one end."""
        other = 1 - end
        reads = READ if self.reading[end] and not self.waiting[other] else 0
        return reads | (WRITE if self.waiting[end] else 0)

    def done(self) -> bool:
        """Tell whether both sides have ended and everything is delivered."""
        return not (any(self.reading) or any(self.waiting))

    def write(self, end: int) -> None:
        """Send what waits for one end. Once the other side has ended, pass that on."""
        if self.waiting[end]:
            try:
                sent = self.ends[end].send(self.waiting[end])
            except BlockingIOError:
                return  # no room after all: the selector says when there is
            self.waiting[end] = self.waiting[end][sent:]
        if not (self.waiting[end] or self.reading[1 - end] or self.told[end]):
            self.told[end] = True
            self.ends[end].shutdown(socket.SHUT_WR)

    def read(self, end: int) -> bool:
        """Take what one end sent and try to pass it on at once. False if nothing was there."""
        other = 1 - end
        if self.waiting[other] or not self.reading[end]:
            return False
        try:
            data = self.ends[end].recv(CHUNK_BYTES)
        except BlockingIOError:
            return False
        self.reading[end] = bool(data)
        self.waiting[other] = data
        self.write(other)
        return True

    def close(self) -> None:
        """Close both ends."""
        for end in self.ends:
            end.close()


class Relay:
    """Moves the bytes of all connections of one run, in a thread of its own."""

    def __init__(self) -> None:
        """Create the relay. Its thread starts with the first connection."""
        self._selector = selectors.DefaultSelector()
        self._wake, self._woken = socket.socketpair()
        self._woken.setblocking(False)
        self._selector.register(self._woken, READ)
        self._lock = threading.Lock()
        self._arriving: list[_Link] = []
        self._links: list[_Link] = []
        self._closing = False
        self._thread: threading.Thread | None = None

    def join(self, outer: socket.socket) -> socket.socket:
        """Take over a connected socket. Return the end of a pair that the data part gets."""
        inner, handed = socket.socketpair()
        inner.setblocking(False)
        outer.setblocking(False)
        with self._lock:
            self._arriving.append(_Link(inner, outer))
            if self._thread is None:
                self._thread = threading.Thread(target=self._carry, name="relay", daemon=True)
                self._thread.start()
        self._wake.send(b"x")
        return handed

    def close(self) -> None:
        """End the thread and close every connection. What was sent until now is passed on."""
        with self._lock:
            if self._closing:
                return
            self._closing = True
        if self._thread is not None:  # without a thread there never was a connection
            self._wake.send(b"x")
            self._thread.join()
        for link in self._links:
            link.close()
        self._links.clear()
        self._selector.close()
        self._wake.close()
        self._woken.close()

    def _carry(self) -> None:
        """Serve the connections until the relay is closed (the loop of the thread)."""
        while self._admit():
            for key, events in self._selector.select():
                if key.data is None:
                    self._woken.recv(CHUNK_BYTES)
                else:
                    link, end = key.data
                    self._serve(link, end, events)
        for link in self._links:
            self._hand_on_the_rest(link)

    def _admit(self) -> bool:
        """Begin to watch the connections that arrived. False once the relay is closing."""
        with self._lock:
            arriving, self._arriving = self._arriving, []
            closing = self._closing
        for link in arriving:
            self._links.append(link)
            self._watch(link)
        return not closing

    def _serve(self, link: _Link, end: int, events: int) -> None:
        """Do at one end of a connection what the selector found possible."""
        if link not in self._links:
            return  # dropped a moment ago, when its other end was served
        try:
            if events & WRITE:
                link.write(end)
            if events & READ:
                link.read(end)
        except OSError:
            self._drop(link)  # one side broke the connection: the other one sees it end
            return
        if link.done():
            self._drop(link)
        else:
            self._watch(link)

    def _watch(self, link: _Link) -> None:
        """Tell the selector what to look for at both ends from now on."""
        for end, connection in enumerate(link.ends):
            wanted = link.wanted(end)
            if wanted == link.watched[end]:
                continue
            if link.watched[end]:
                self._selector.unregister(connection)
            if wanted:
                self._selector.register(connection, wanted, (link, end))
            link.watched[end] = wanted

    def _drop(self, link: _Link) -> None:
        for end, connection in enumerate(link.ends):
            if link.watched[end]:
                self._selector.unregister(connection)
        link.close()
        self._links.remove(link)

    def _hand_on_the_rest(self, link: _Link) -> None:
        """At the end of the run: pass on what the data part sent last, as far as it goes at once.

        A data part may end right after it sent something (a report nobody answers). Without
        this the last bytes would be lost with the pair, which a socket of its own would have
        delivered.
        """
        try:
            link.write(OUTER)
            while link.read(INNER):
                continue
        except OSError:
            return  # the source is gone: nobody is left to hand anything to
