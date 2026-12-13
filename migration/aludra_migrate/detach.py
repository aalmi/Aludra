"""Running a changing step apart from the login that started it.

The owner starts prepare, commit, rollback and cleanup over SSH, mostly over Wi-Fi. These steps
stop the photo frame, open the system for writing and start the frame again at their end. Were
the step a child of the login, a broken connection would take it along in the middle: the
tablet would stay dark and writable until somebody logged in again.

On the running device a changing step therefore starts itself once more as a transient system
service (`systemd-run`). That run belongs to systemd, not to the login, and goes to its end
whatever happens to SSH or to the terminal. Its output reaches the terminal (`--pipe`) as long
as there is one, and always the log in /run. `systemd-run --wait` hands back its exit status.
A second start while one runs is refused by systemd, because the unit name is taken.
"""

from __future__ import annotations

import os
import signal
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import FrameType
from typing import TextIO

from .host import MigrationError

UNIT = "aludra-migration"
APART = "ALUDRA_MIGRATION_APART"  # set in the run that systemd-run started
LOG = "/run/aludra-migration.log"
STEPS = ("prepare", "commit", "rollback", "cleanup")
SIGNALS = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)


def needed(step: str, on_device: bool) -> bool:
    """Tell whether this step has to be started apart first (not yet, and on the device)."""
    return step in STEPS and on_device and os.environ.get(APART) != "1"


def command(argv: list[str], program: Path) -> list[str]:
    """Return the systemd-run command that runs `program` with `argv` as a system service."""
    start = [sys.executable, "-u", "-B"]
    environment = [f"--setenv={APART}=1"]
    if program.name == "__main__.py":  # started as `python3 -m aludra_migrate`
        start += ["-m", program.parent.name]
        environment.append(f"--setenv=PYTHONPATH={program.parent.parent}")
    else:  # the tool as one file: the bundle's or the installed one
        start.append(str(program))
    options = ["--quiet", "--wait", "--pipe", "--collect", "--same-dir", "--service-type=exec"]
    return ["systemd-run", f"--unit={UNIT}", *options, *environment, *start, *argv]


def start_apart(argv: list[str], program: Path) -> None:
    """Replace this process by systemd-run starting the step apart. Return only on failure."""
    print(f"the step runs as {UNIT}.service, and a broken connection does not stop it (log: {LOG})")
    sys.stdout.flush()
    try:
        os.execvp("systemd-run", command(argv, program))  # noqa: S606  # no shell involved
    except OSError as error:
        raise MigrationError(f"systemd-run could not be started: {error}") from error


class _Tee:
    """Output to the terminal while there is one, and to the log in any case."""

    def __init__(self, terminal: TextIO, log: TextIO) -> None:
        self.terminal: TextIO | None = terminal
        self.log = log

    def write(self, text: str) -> int:
        self.log.write(text)
        self.log.flush()
        if self.terminal is not None:
            try:
                self.terminal.write(text)
                self.terminal.flush()
            except OSError:  # the connection is gone: go on without it
                self.terminal = None
        return len(text)

    def flush(self) -> None:
        self.log.flush()


def _stopped(number: int, _frame: FrameType | None) -> None:
    raise MigrationError(f"stopped by signal {signal.Signals(number).name}")


@contextmanager
def signals_end_the_step() -> Iterator[None]:
    """Let a signal end the step like a failure: the units it stopped are started again."""
    before = {number: signal.signal(number, _stopped) for number in SIGNALS}
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def keep_output(step: str, log_path: Path) -> TextIO:
    """In the run apart: write the output to the log as well, and outlive the terminal."""
    log = log_path.open("a", encoding="utf-8")  # open for the whole run
    log.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} {step}\n")
    sys.stdout = _Tee(sys.stdout, log)
    sys.stderr = _Tee(sys.stderr, log)
    return log
