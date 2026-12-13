"""Runs the real service for the tests of the display: test mode, mock sources, generated photos.

Uses the stack of the service tests (tests/lib/stack.py): a temporary data directory, local
stand-ins for every network source, no system commands. Nothing needs the internet.

    python3 -m display.tests.real_service [--port 18042]      (from the project directory)

Prints "ready" once the service answers and runs until SIGTERM or Ctrl-C. Then it stops the
service and the mock sources and removes the data.
"""

from __future__ import annotations

import argparse
import select
import shutil
import signal
import socket
from pathlib import Path

from tests.lib import stack

DEFAULT_PORT = 18042
# Equal start and end mean no night rest at any hour: a test that switches the night rest on
# must not darken the screen (and hide what the next test taps) when it runs late at night.
# The language counts as chosen: no question about it stands in front of what the tests tap.
NO_NIGHT = {"night_from": "00:00", "night_until": "00:00", "language_decided": True}
STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT)


class StopSignals:
    """Notes SIGTERM and SIGINT and lets the main thread wait for one of them.

    The kernel hands a signal for the process to any of its threads, here often a thread of
    the mock sources. Python then runs the handler only when the main thread executes code
    again, and a main thread blocked in a lock (`threading.Event.wait()`) or a sleep is not
    woken: the process waited for ever with its service running. So the C level of the signal
    module writes a byte into a socket (`signal.set_wakeup_fd`), which wakes the main thread
    wherever the signal arrived. The handler only appends to a list: it runs between two steps
    of the main thread, so it must not take a lock the main thread may hold.
    """

    def __init__(self) -> None:
        """Install the handlers. A signal from now on is noted, also before `wait` begins."""
        self.received: list[int] = []
        self._reader, writer = socket.socketpair()
        self._writer = writer
        for sock in (self._reader, writer):
            sock.setblocking(False)
        signal.set_wakeup_fd(writer.fileno())
        for number in STOP_SIGNALS:
            signal.signal(number, lambda number, _frame: self.received.append(number))

    def wait(self) -> int:
        """Block until one of the signals came. Return its number."""
        while not self.received:
            select.select([self._reader], [], [])
            self._drain()
        return self.received[0]

    def _drain(self) -> None:
        try:
            while self._reader.recv(64):
                pass
        except BlockingIOError:
            return  # empty: everything written so far is read


def main() -> None:
    """Start the stack on the given port and keep it until SIGTERM or Ctrl-C."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--token-file", type=Path, help="where the display reads its token")
    options = parser.parse_args()
    # The display may only talk to one address, so the service gets the port the tests know.
    stack.free_port = lambda: int(options.port)
    stop = StopSignals()
    with stack.ServiceStack(NO_NIGHT, wait_for_sources=False) as running:
        if options.token_file:
            # The data directory of the service has a new name each time, the display one name.
            options.token_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(running.data_dir / "run/aludra/display-token", options.token_file)
        print("ready", flush=True)
        stop.wait()


if __name__ == "__main__":
    main()
