"""Starting programs of the system. Always with a list of arguments, never through a shell."""

from __future__ import annotations

import subprocess

from .. import journal


def output_of(*command: str, timeout_s: float = 15) -> str:
    """Run a program and return what it printed, or '' if it cannot be run or takes too long."""
    try:
        done = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout_s, check=False
        )
    except (OSError, subprocess.SubprocessError) as error:
        _note(command, error)
        return ""
    return done.stdout


def succeeds(*command: str, timeout_s: float = 15) -> bool:
    """Run a program and tell whether it ended with success."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=timeout_s, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        _note(command, error)
        return False
    return done.returncode == 0


def _note(command: tuple[str, ...], error: BaseException) -> None:
    """Report a program that failed by its name only: its arguments may hold a key or a password.

    The text of `TimeoutExpired` names the whole command line, so it is replaced.
    """
    if isinstance(error, subprocess.TimeoutExpired):
        error = TimeoutError(f"no end after {error.timeout:g} s")
    journal.note(f"run {command[0]}", error)


class SystemManager:
    """Asks systemd to start, restart or stop things. In test mode nothing is run."""

    def __init__(self, test: bool) -> None:
        """Create the manager. `test` switches all commands off."""
        self.test = test

    def control(self, *arguments: str) -> None:
        """Run `systemctl --no-block <arguments>` without waiting for it."""
        if self.test:
            return
        try:
            subprocess.Popen(["systemctl", "--no-block", *arguments])
        except OSError as error:
            journal.note("systemctl", error)
