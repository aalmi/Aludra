"""Ending the processes of a confined run: its namespace, its group, and telling when it ended.

At the end of every run of a data part, in time or stopped (`watch.wait`), and of the image
converter (`photos/ffmpeg.py`), nothing of it may be left running.
"""

from __future__ import annotations

import os
import signal
import socket
from typing import Any


def end_namespace(channel: socket.socket) -> bool:
    """Kill the first process of the namespace of a confined run, and so all of it.

    True if the run had made a namespace (its handle arrived), also if that ended already.

    That process sent a pidfd of itself through `channel` before it loaded anything foreign
    (`frame_runner.confinement`), so it is ended whatever became of its starter and whichever
    group or session it is in. A pidfd names one process for good: once that has ended,
    nothing is killed. Without a message there is no namespace (the run is not confined, or
    the starter failed before it made one), and nothing happens.
    """
    try:
        channel.setblocking(False)
        handles = socket.recv_fds(channel, 1, 1)[1]
    except OSError:
        return False  # nothing was sent, or the channel is closed: no namespace to end
    for handle in handles:
        _kill(handle)
    return bool(handles)


def _kill(handle: int) -> None:
    """Kill the process the pidfd `handle` names, if it still runs, and close the pidfd."""
    # Linux only, like the confinement. Looked up so that the checks pass on macOS as well.
    send = getattr(signal, "pidfd_send_signal", None)
    try:
        if send is not None:
            send(handle, signal.SIGKILL)
    except ProcessLookupError:
        return  # the namespace ended by itself: nothing left to kill
    finally:
        os.close(handle)


def kill_group(group: int) -> bool:
    """Kill a process group. False if nothing of it was left."""
    try:
        os.killpg(group, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def ended(process: Any) -> bool:
    """Tell whether the process has ended, without collecting it where the system allows.

    Until it is collected its number cannot go to another process, so the group of that
    number is still its own when `watch.wait` kills it. macOS has no `waitid` in Python: there
    the process is collected (development only, the device runs Linux).
    """
    if not hasattr(os, "waitid"):
        return process.poll() is not None
    flags = os.WEXITED | os.WNOHANG | os.WNOWAIT
    return os.waitid(os.P_PID, process.pid, flags) is not None
