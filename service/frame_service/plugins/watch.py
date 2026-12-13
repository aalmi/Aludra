"""Waiting for a running data part: answering its broker, and stopping it where it must end.

The executor starts the data part (`executor.py`) and waits here for its end.
"""

from __future__ import annotations

import select
import socket
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import ending
from .broker import Broker
from .files_limit import exceeds_limit

# How often the executor looks whether the process ended and what it has stored while it waits.
LOOK_S = 0.25
# The longest the executor waits for the rest of a message of the broker channel, or for room to
# send its answer: a data part that sends half a message and then sleeps, or never reads, must
# not hold the executor past the time limit.
CHANNEL_WAIT_S = 1.0
TIMED_OUT, TOO_MUCH_STORED = "timed out", "it stored more files than it may"


def _answer(channel: socket.socket, broker: Broker, left: float) -> bool:
    """Answer one request of the broker channel. False once the channel is useless.

    Reading the rest of the message and sending the answer wait at most `CHANNEL_WAIT_S` and
    never past the deadline: then the channel counts as broken.
    """
    channel.settimeout(min(CHANNEL_WAIT_S, max(left, 0.001)))
    return broker.answer(channel)


def _watch(
    process: Any, deadline: float, channel: socket.socket, broker: Broker, files_dir: Path
) -> str:
    """Answer the broker until the process ends. Return why it has to be stopped early, or ''."""
    listening = True
    while not ending.ended(process):
        left = deadline - time.monotonic()
        if left <= 0:
            return TIMED_OUT
        if exceeds_limit(files_dir):
            return TOO_MUCH_STORED
        readable = [channel] if listening else []
        ready = select.select(readable, [], [], min(LOOK_S, left))[0]
        if ready and not _answer(channel, broker, left):
            # Closed, broken or too slow: nothing more to answer, and a data part that keeps
            # writing into the channel gets an error instead of waiting for a reader.
            listening = False
            channel.close()
    return ""


@dataclass(frozen=True)
class Started:
    """A started data part: its starter, and the socket the handle on its namespace comes by."""

    process: Any
    handle: socket.socket


def wait(
    started: Started, deadline: float, channel: socket.socket, broker: Broker, files_dir: Path
) -> str:
    """Answer the broker until the process ends. Return why it was stopped early, or ''.

    Stopped is a process that reaches the deadline or stores more than it may: its directory
    lies in memory, and a run of 30 s could fill it long before the end. After every run,
    stopped or not, the namespace of a confined data part is ended, then the whole group of
    the starter, before the starter is collected: a data part must not leave anything running,
    also not when its starter has ended before it. That happens whatever goes wrong while
    watching it: an error on the way must not leave the data part running.
    """
    process = started.process
    stopped = TIMED_OUT  # what holds if watching it fails
    try:
        stopped = _watch(process, deadline, channel, broker, files_dir)
    finally:
        try:
            ending.end_namespace(started.handle)
        finally:
            ending.kill_group(process.pid)
            process.wait()
    return stopped
