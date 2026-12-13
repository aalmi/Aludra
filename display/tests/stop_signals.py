#!/usr/bin/env python3
"""The display ends in order with status 0 on SIGTERM (systemctl stop) and SIGINT (Ctrl-C).

    python3 -m display.tests.stop_signals <display program>      (from the project directory)

Starts the real program as the checks run it (offscreen, the environment of display/tools/lib.sh),
waits for its first frame, sends the signal and expects status 0 within a time limit, ended by
the event loop and not by the fallback for a teardown that hangs (src/stop_signals.h).
Called by display/tools/check.sh. Prints one line per signal. Exits with 1 if one failed.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import IO, cast

FIRST_FRAME = "first frame"
STOPPING = "asked to stop"
FALLBACK = "did not end in time"
# Drawing in software in a busy container can take long before the first frame.
START_LIMIT_S = 60.0
# The program's own fallback ends it after 5 s. An orderly end takes well under a second.
STOP_LIMIT_S = 10.0


class Output:
    """Collects what the program writes to stderr (where Qt logs) and tells when a text came."""

    def __init__(self, stream: IO[str]) -> None:
        """Start reading `stream` in a thread of its own."""
        self.lines: list[str] = []
        self.changed = threading.Condition()
        threading.Thread(target=self._read, args=(stream,), daemon=True).start()

    def _read(self, stream: IO[str]) -> None:
        for line in stream:
            with self.changed:
                self.lines.append(line.rstrip("\n"))
                self.changed.notify_all()

    def wait_for(self, text: str, limit_s: float) -> bool:
        """Wait until a line contains `text`. False after `limit_s`."""
        with self.changed:
            return self.changed.wait_for(lambda: self.saw(text), timeout=limit_s)

    def saw(self, text: str) -> bool:
        """Tell whether a line contains `text`."""
        return any(text in line for line in self.lines)


def environment(runtime: str) -> dict[str, str]:
    """Return the environment of the checks, drawing offscreen into a window of fixed size."""
    return {
        **os.environ,
        "QT_QPA_PLATFORM": "offscreen",
        "ALUDRA_SIZE": "1280x800",
        "XDG_RUNTIME_DIR": runtime,
    }


def stop_with(program: Path, number: signal.Signals) -> str:
    """Start the display, send it `number`. Return what went wrong, or "" if it ended well."""
    with tempfile.TemporaryDirectory() as runtime:
        process = subprocess.Popen(
            [str(program)],
            env=environment(runtime),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        output = Output(cast(IO[str], process.stderr))  # asked for with PIPE
        try:
            if not output.wait_for(FIRST_FRAME, START_LIMIT_S):
                return f"no first frame within {START_LIMIT_S:g} s"
            started = time.monotonic()
            process.send_signal(number)
            status = process.wait(timeout=STOP_LIMIT_S)
        except subprocess.TimeoutExpired:
            return f"still running {STOP_LIMIT_S:g} s after the signal"
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        return verdict(status, output, time.monotonic() - started)


def verdict(status: int, output: Output, seconds: float) -> str:
    """Return what is wrong with an end after the signal, or ""."""
    if status != 0:
        return f"ended with status {status} after {seconds:.1f} s"
    if output.saw(FALLBACK):
        return f"ended by the fallback after {seconds:.1f} s, not by the event loop"
    if not output.saw(STOPPING):
        return "ended with 0 but did not log that it was asked to stop"
    return ""


def main() -> int:
    """Check both signals. Return 1 if one of them did not end the display well."""
    program = Path(sys.argv[1])
    failed = 0
    for number in (signal.SIGTERM, signal.SIGINT):
        problem = stop_with(program, number)
        print(f"{number.name}: {problem or 'status 0'}", flush=True)
        failed |= bool(problem)
    return failed


if __name__ == "__main__":
    sys.exit(main())
