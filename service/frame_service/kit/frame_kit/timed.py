"""One GET request within a time limit as a whole, and no larger than a size limit.

`fetch` is what `net` (the requests of data parts) and the core of the service
(`frame_service/net.py`) share: both keep the same time limit the same way and differ only in
their rule for redirects, which they hand over. A data part uses `net`, not this module.

The time limit covers everything a request waits for: looking up the name, connecting, the
head of the answer, every redirect and the body. None of these has a limit of that kind by
itself: `getaddrinfo` knows no time limit at all, and a socket only one per wait, so a server
that sends a byte now and then would be waited for as long as it likes.
"""

from __future__ import annotations

import http.client
import socket
import threading
import time
import urllib.request
from collections.abc import Mapping
from typing import Any

from . import identity

READ_CHUNK = 16 * 1024
# Name lookups that may run at the same time. A lookup that is given up goes on until the
# resolver gives up as well. While all of these hang, further ones wait for a place and run
# out of time too, instead of starting a thread each.
LOOKUPS = threading.BoundedSemaphore(4)


class Late(Exception):  # noqa: N818 - not a fault of the kit: the source took too long
    """The whole request took longer than its time limit."""


class TooLarge(ValueError):  # noqa: N818 - not a fault of the kit: the answer is what it is
    """The answer is longer than the size limit of the request."""


class _Deadline:
    """The time limit of a whole request, redirects included.

    Every connection waits at most for the time that is left. A server that sends its head
    byte by byte would still be waited for per byte. So when the time is up, a timer shuts
    the connections of the request down, and the read that waits ends at once.
    """

    def __init__(self, seconds: float) -> None:
        self.at = time.monotonic() + seconds
        self.expired = False
        self._lock = threading.Lock()
        self._connections: list[socket.socket] = []
        self._timer = threading.Timer(seconds, self._expire)
        self._timer.daemon = True

    def __enter__(self) -> _Deadline:
        self._timer.start()
        return self

    def __exit__(self, *_exception: object) -> None:
        self._timer.cancel()
        with self._lock:
            for connection in self._connections:
                connection.close()

    def left(self) -> float:
        """Return the seconds left. Raise `Late` if there are none."""
        left_s = self.at - time.monotonic()
        if left_s <= 0 or self.expired:
            raise Late
        return left_s

    def passed(self) -> bool:
        """Tell whether the time is up (a wait that ended with it failed for that reason)."""
        return self.expired or time.monotonic() >= self.at

    def watch(self, connection: socket.socket) -> None:
        """Shut `connection` down when the time is up (through a copy: TLS takes it over)."""
        with self._lock:
            self._connections.append(connection.dup())
        if self.expired:
            self._expire()

    def _expire(self) -> None:
        with self._lock:
            self.expired = True
            for connection in self._connections:
                _shut_down(connection)


def _shut_down(connection: socket.socket) -> None:
    """End a connection. A read that waits on it returns at once."""
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        return  # closed already: nothing waits on it any more


def _look_up(host: str, port: int, deadline: _Deadline) -> list[tuple[Any, ...]]:
    """Return the addresses of a host, looked up within the time that is left.

    The lookup runs in a thread of its own, which is left behind when the time is up (it
    ends when the resolver gives up). What the lookup raises is raised here.
    """
    answer: list[Any] = []

    def ask() -> None:
        try:
            answer.append(socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM))
        except Exception as error:  # noqa: BLE001 - handed to the asker below, not kept here
            answer.append(error)
        finally:
            LOOKUPS.release()

    if not LOOKUPS.acquire(timeout=deadline.left()):
        raise Late
    thread = threading.Thread(target=ask, name="lookup", daemon=True)
    try:
        thread.start()
    except BaseException:
        LOOKUPS.release()  # no thread, so nothing else gives the place back
        raise
    thread.join(max(0.0, deadline.at - time.monotonic()))
    if not answer:
        raise Late
    if isinstance(answer[0], Exception):
        raise answer[0]
    # one entry per address: the lookup lists an address once per kind of socket it knows
    return list(dict.fromkeys(entry[4][:2] for entry in answer[0]))


def _attempt(target: tuple[Any, ...], deadline: _Deadline, source: Any) -> socket.socket | OSError:
    """Return the connection to one address, or what kept it from being made."""
    try:
        # `target` is an address already, so nothing is looked up a second time
        return socket.create_connection(target, deadline.left(), source)
    except OSError as error:
        return error


def _connect(address: tuple[str, int], deadline: _Deadline, source: Any) -> socket.socket:
    """Connect to a host within the time that is left, trying its addresses in turn."""
    failure = OSError("the host has no address")
    for target in _look_up(address[0], address[1], deadline):
        result = _attempt(target, deadline, source)
        if isinstance(result, socket.socket):
            return result
        failure = result
    raise failure


def _timed(base: type[http.client.HTTPConnection], deadline: _Deadline) -> Any:
    """Return a connection class like `base` whose connections keep to `deadline`."""

    class Timed(base):  # type: ignore[valid-type,misc]  # a subclass of either connection
        def __init__(self, *arguments: Any, **options: Any) -> None:
            super().__init__(*arguments, **options)

            def create(address: Any, _timeout: Any = None, source: Any = None) -> socket.socket:
                connection = _connect(address, deadline, source)
                deadline.watch(connection)
                return connection

            self._create_connection = create

    return Timed


class _TimedHTTP(urllib.request.HTTPHandler):
    def __init__(self, deadline: _Deadline) -> None:
        super().__init__()
        self._deadline = deadline

    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_timed(http.client.HTTPConnection, self._deadline), req)


class _TimedHTTPS(urllib.request.HTTPSHandler):
    def __init__(self, deadline: _Deadline) -> None:
        super().__init__()
        self._deadline = deadline

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_timed(http.client.HTTPSConnection, self._deadline), req)


def _wait_at_most(response: Any, seconds: float) -> None:
    """Let the next read of the answer wait no longer than `seconds`.

    The socket lies inside the answer of http.client (`fp.raw._sock`, there in every
    CPython 3). Should it not be found, every read still waits at most the whole limit.
    """
    connection = getattr(getattr(getattr(response, "fp", None), "raw", None), "_sock", None)
    if isinstance(connection, socket.socket):
        connection.settimeout(max(seconds, 0.001))


def _read(response: Any, limit_bytes: int, deadline: _Deadline) -> bytes:
    """Read the body in pieces until it ends, passes `limit_bytes` or `deadline` has come.

    An answer that ends before the length its head announced is cut off: http.client then
    simply gives no more, so the rest it still expected (`length`) tells.
    """
    pieces: list[bytes] = []
    received = 0
    while received <= limit_bytes:
        _wait_at_most(response, deadline.left())
        try:
            piece = response.read1(min(READ_CHUNK, limit_bytes + 1 - received))
        except socket.timeout:
            raise Late from None
        if not piece:
            break
        pieces.append(piece)
        received += len(piece)
    if received > limit_bytes:
        raise TooLarge("answer larger than the limit")
    if getattr(response, "length", None):
        raise ValueError("answer is cut off")
    return b"".join(pieces)


def fetch(
    url: str,
    headers: Mapping[str, str],
    redirects: urllib.request.HTTPRedirectHandler,
    *,
    limit_bytes: int,
    timeout_s: float,
) -> tuple[bytes, str]:
    """Return the body of the answer to a GET request as it was sent, and its `Content-Encoding`.

    The caller has checked the address. `redirects` decides which redirects are followed.
    The request names the frame (`identity.user_agent()`), whatever `headers` say.

    Raises:
        Late: The request as a whole took longer than `timeout_s`.
        ValueError: The answer is longer than `limit_bytes` or ends before its length.
        OSError, http.client.HTTPException: As urllib raises them, among them
            urllib.error.HTTPError for an answer with an error status.
    """
    sent = {**headers, "User-Agent": identity.user_agent()}
    request = urllib.request.Request(url, headers=sent)  # noqa: S310 - scheme checked by the caller
    with _Deadline(timeout_s) as deadline:
        opener = urllib.request.build_opener(redirects, _TimedHTTP(deadline), _TimedHTTPS(deadline))
        try:
            with opener.open(request, timeout=timeout_s) as response:
                data = _read(response, limit_bytes, deadline)
                encoding = str(response.headers.get("Content-Encoding", "")).strip().lower()
        except (OSError, ValueError, http.client.HTTPException):
            # what failed because the time ran out (the connection was shut down) is late
            if deadline.passed():
                raise Late from None
            raise
    return data, encoding
