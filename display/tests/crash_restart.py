#!/usr/bin/env python3
"""A widget that crashes the display again and again is switched off.

    python3 -m display.tests.crash_restart <display program>      (from the project directory)

Aborting JavaScript can crash Qt, but only now and then. So the real program is killed here at
the moment its watchdog has written down whom it aborts, as a crash would end it, and started
again, as systemd does. Two such crashes are enough: the third display has to leave the widget
out, report it to the service and drop the record. Once with a card that never ends when it is
handed its data (tests/plugins/blocking), and once with a large view that is never finished being
created (tests/plugins/stuck) and stands in the large area for good.
The mock service stands in for the service (ALUDRA_SERVICE). Exits with 1 if something is wrong.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import IO, Any, Callable, cast

from display.tests.stop_signals import Output, environment

ABORTED = "JavaScript aborted"
CRASHES = 2
SCENARIOS: dict[str, dict[str, Any]] = {
    "blocking": {"plugins": {"blocking": {"data": {"block": True}}}},
    "stuck": {
        "state": {"layout": {"main": "stuck"}},
        "plugins": {"stuck": {"has_detail": True, "data": {}}},
    },
}
# From the start until the abort: all widgets are compiled, then 5 s of processor time are used
# up. On a crowded machine that takes many times as long.
LIMIT_S = 200.0
# A widget that is loaded after all blocks for the limit of the watchdog (5 s) and two looks.
QUIET_S = 9.0
STEP_S = 0.02


def ask(path: str, body: Any = None) -> Any:
    """Return the answer of the mock service. With `body` it is a POST."""
    request = urllib.request.Request(  # noqa: S310 (the mock service of the checks)
        os.environ["ALUDRA_SERVICE"] + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as answer:  # noqa: S310 (as above)
        return json.load(answer)


def within(limit_s: float, true: Callable[[], bool]) -> bool:
    """Wait until `true()`. False after `limit_s`."""
    end = time.monotonic() + limit_s
    while not true():
        if time.monotonic() > end:
            return False
        time.sleep(STEP_S)
    return True


def lines(record: Path) -> int:
    """Return how many aborts are on record."""
    return len(record.read_text(encoding="utf-8").splitlines()) if record.exists() else 0


def start(program: Path, record: Path) -> tuple[subprocess.Popen[str], Output]:
    """Start the display with this record of aborts."""
    process = subprocess.Popen(
        [str(program)],
        env={**environment(str(record.parent)), "ALUDRA_ABORTS_FILE": str(record)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    return process, Output(cast(IO[str], process.stderr))


def crash(program: Path, record: Path, widget: str) -> str:
    """Let the widget block once and end the display right then. Return what went wrong, or "".

    The service takes no report meanwhile: should the display live on for a moment, it cannot
    settle the matter itself, and the next one learns of it from the record alone.
    """
    ask("/mock/scenario", {**SCENARIOS[widget], "refuse": ["/api/v2/display"]})
    before = lines(record)
    process, _output = start(program, record)
    noted = within(LIMIT_S, lambda: lines(record) > before)
    process.kill()
    process.wait()
    return "" if noted else f"no abort on record within {LIMIT_S:g} s"


def left_out(program: Path, record: Path, widget: str) -> str:
    """Start the display after the crashes. Return what is wrong with it, or ""."""
    ask("/mock/scenario", SCENARIOS[widget])
    report = {"failed": {"plugin": widget, "reason": "blocked"}}
    process, output = start(program, record)
    try:
        if not within(LIMIT_S, lambda: report in ask("/mock/reports")):
            return f"the widget was not reported within {LIMIT_S:g} s"
        if output.wait_for(ABORTED, QUIET_S):
            return "the widget was loaded and blocked the display again"
        if lines(record):
            return "the service knows, but the record was not dropped"
        return "" if process.poll() is None else f"ended with status {process.returncode}"
    finally:
        process.kill()
        process.wait()


def check(program: Path, widget: str) -> str:
    """Crash the display twice and look at the third start. Return what is wrong, or ""."""
    with tempfile.TemporaryDirectory() as directory:
        record = Path(directory) / "aborts"
        problem = ""
        for _ in range(CRASHES):
            problem = problem or crash(program, record, widget)
        return problem or left_out(program, record, widget)


def main() -> int:
    """Check every widget. Return 1 if something is wrong with one."""
    program = Path(sys.argv[1])
    failed = 0
    for widget in SCENARIOS:
        problem = check(program, widget)
        print(f"{widget}: {problem or 'left out after two crashes'}", flush=True)
        failed |= bool(problem)
    return failed


if __name__ == "__main__":
    sys.exit(main())
