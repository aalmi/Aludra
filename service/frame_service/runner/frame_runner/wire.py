"""Messages between a data part and the connection broker of the service.

One message is one line of JSON (an object, at most `MESSAGE_MAX` bytes). An answer that
grants a connection carries the connected socket as a file descriptor (`SCM_RIGHTS`), so the
data part can use a connection it could never open itself.
"""

from __future__ import annotations

import json
import socket
from typing import Any

MESSAGE_MAX = 1024
MAX_FDS = 1


class WireError(Exception):
    """The other side sent something that is no message, or nothing."""


def send(channel: socket.socket, message: dict[str, Any], fds: tuple[int, ...] = ()) -> None:
    """Send one message, with the given descriptors attached."""
    line = json.dumps(message).encode() + b"\n"
    if len(line) > MESSAGE_MAX:
        raise WireError("message too long")
    if fds:
        socket.send_fds(channel, [line], list(fds))
    else:
        channel.sendall(line)


def receive(channel: socket.socket) -> tuple[dict[str, Any], list[int]]:
    """Read one message and the descriptors that came with it.

    Raises:
        WireError: The channel was closed, the line is too long or no JSON object. The
            descriptors received until then are closed.
    """
    data, fds = b"", []
    try:
        while not data.endswith(b"\n"):
            part, more, _flags, _address = socket.recv_fds(channel, MESSAGE_MAX, MAX_FDS)
            fds.extend(more)
            if not part:
                raise WireError("channel closed")
            data += part
            if len(data) > MESSAGE_MAX:
                raise WireError("message too long")
        message = json.loads(data)
        if not isinstance(message, dict):
            raise WireError("message is no object")
    except (WireError, ValueError, OSError, RecursionError) as error:
        # RecursionError: a line of brackets, nested deeper than Python goes
        for fd in fds:
            _close(fd)
        raise WireError(str(error)) from None
    return message, fds


def _close(fd: int) -> None:
    try:
        socket.close(fd)
    except OSError:
        return  # already closed: nothing left to release
