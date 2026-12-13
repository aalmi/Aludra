"""Bodies of JSON requests: small, and read within a time limit as a whole.

The limit per read alone (30 s) would keep a client that sends a byte every 29 s for days,
and with it a thread and one of the places of the server (`slots.py`).

A stranger may send a body too (the public routes: asking for a pairing code, entering it).
While the service waits for it, such a connection counts as waiting, as it did before its
head was complete and as it does for its whole answer (`Slots.answering_stranger`): otherwise
a few addresses that announce a body and never send it would hold every place of the network,
each for the whole time limit, and keep the phones out.
"""

from __future__ import annotations

import io
import socket
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .http import Request

# A JSON body is at most a few hundred kilobytes: even a slow Wi-Fi brings it in seconds.
JSON_BODY_S = 15.0
# What a route open to anyone in the network takes: a pairing code, or nothing.
PUBLIC_JSON_MAX_BYTES = 1024
# A browser sends these few bytes in one piece with the head. Three seconds are plenty.
STRANGER_BODY_S = 3.0


def read_json_body(request: Request, length: int) -> bytes:
    """Read the body of a JSON request within its time limit as a whole (`read_body`).

    A paired device or the display gets `body_s`. A stranger gets `STRANGER_BODY_S` at most,
    and meanwhile its connection can be pushed out like one whose head is still missing
    (it is since its head was read, `Request._handle`).
    """
    connection, per_read_s = request.connection, request.timeout
    if request.caller.is_paired:
        return read_body(connection, request.rfile, length, request.body_s, per_read_s)
    seconds = min(request.body_s, STRANGER_BODY_S)
    return read_body(connection, request.rfile, length, seconds, per_read_s)


def read_body(
    connection: socket.socket,
    rfile: io.BufferedIOBase,
    length: int,
    seconds: float,
    per_read_s: float,
) -> bytes:
    """Read `length` bytes within `seconds`. Raises socket.timeout after them.

    Raises ConnectionError if the peer ends the connection before. Afterwards every read of
    the connection waits `per_read_s` again.
    """
    end = time.monotonic() + seconds
    pieces: list[bytes] = []
    remaining = length
    try:
        while remaining > 0:
            left = end - time.monotonic()
            if left <= 0:
                raise socket.timeout("the body of a request took too long")
            connection.settimeout(min(left, per_read_s))
            piece = rfile.read1(remaining)
            if not piece:
                raise ConnectionError("connection closed in the middle of a request")
            pieces.append(piece)
            remaining -= len(piece)
    finally:
        connection.settimeout(per_read_s)
    return b"".join(pieces)
