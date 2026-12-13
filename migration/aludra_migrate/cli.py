"""The command line of the migration (docs/updates.md says when to use which step)."""

from __future__ import annotations

import argparse
import fcntl
import os
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from . import cleanup, detach, layout, phases, report
from .host import Host, MigrationError

STEPS = {
    "check": "tell what the next step would do and whether it can (changes nothing)",
    "status": "tell the state of the device (changes nothing)",
    "prepare": "put the new state in place beside the old one (the device keeps the old)",
    "commit": "switch to the new state (then restart)",
    "rollback": "switch back to the old state (then restart), possible until cleanup",
    "cleanup": "remove the old state for good, after the device has been checked",
    "resume": "finish an interrupted switch (run at boot by the resume unit)",
}
EXIT_FAILED, EXIT_REFUSED = 1, 2
# They add or remove users with the programs of the system that runs: that has to be the device.
NEED_RUNNING = ("prepare", "cleanup")


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="aludra-migrate",
        description="Move a device from the software before the rename to Aludra.",
    )
    parser.add_argument(
        "step", choices=STEPS, help=". ".join(f"{k}: {v}" for k, v in STEPS.items())
    )
    parser.add_argument(
        "--bundle",
        type=Path,
        default=Path(sys.argv[0]).resolve().parent,
        help="the unpacked bundle (default: the folder this program lies in)",
    )
    parser.add_argument(
        "--remove-backups",
        action="store_true",
        help=f"cleanup: also remove the backups made by hand ({layout.BACKUPS})",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("/"),
        help="the system of the device mounted at this folder, e.g. from a rescue stick"
        " (status, check, commit and rollback only)",
    )
    return parser.parse_args(argv)


@contextmanager
def _alone(host: Host) -> Iterator[None]:
    """Hold a lock for the duration of a step, so that two runs never work side by side.

    On the running device the lock file lies in memory. In a system mounted elsewhere `/run`
    is a folder of its disk: there the file is removed again, while the lock is still held.
    """
    path = host.path(layout.LOCK)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise MigrationError("another run of the migration is under way") from error
        if not _same_file(lock.fileno(), path):  # the run before removed it meanwhile
            raise MigrationError("another run of the migration is under way")
        try:
            yield
        finally:
            if not host.live:
                path.unlink(missing_ok=True)


def _same_file(descriptor: int, path: Path) -> bool:
    try:
        return os.path.samestat(os.fstat(descriptor), path.stat())
    except OSError:  # no file of that name any more
        return False


def _changing(arguments: argparse.Namespace, host: Host) -> Callable[[], None]:
    steps: dict[str, Callable[[], None]] = {
        "prepare": lambda: phases.prepare(host, arguments.bundle),
        "commit": lambda: phases.commit(host),
        "rollback": lambda: phases.rollback(host),
        "cleanup": lambda: cleanup.cleanup(host, arguments.remove_backups),
        "resume": lambda: phases.resume(host),
    }
    return steps[arguments.step]


def _start_apart(argv: Sequence[str] | None, arguments: argparse.Namespace) -> None:
    """Start the step once more as a system service, with the bundle named absolutely."""
    given = list(sys.argv[1:] if argv is None else argv)
    program = Path(sys.argv[0]).resolve()
    detach.start_apart([*given, "--bundle", str(arguments.bundle.resolve())], program)


def main(argv: Sequence[str] | None = None, host: Host | None = None) -> int:
    """Run one step. Return the exit status (0 done, 1 failed or refused, 2 not run as root)."""
    arguments = _arguments(argv)
    host = host or Host(arguments.root)
    on_device = arguments.root == Path("/")
    if os.geteuid() != 0 and on_device:
        print("aludra-migrate: run it as root", file=sys.stderr)
        return EXIT_REFUSED
    try:
        if detach.needed(arguments.step, on_device and host.live):
            _start_apart(argv, arguments)
        if os.environ.get(detach.APART) == "1":
            detach.keep_output(arguments.step, Path(detach.LOG))
        if arguments.step == "status":
            return report.status(host)
        if arguments.step == "check":
            return report.check(host, arguments.bundle)
        if not host.live and arguments.step in NEED_RUNNING:
            raise MigrationError(
                "this step needs the running device, not a system mounted elsewhere"
            )
        with _alone(host), detach.signals_end_the_step():
            _changing(arguments, host)()
    except (MigrationError, OSError) as error:
        # Everything done until here stays valid. The step can be run again.
        print(f"aludra-migrate {arguments.step}: {error}", file=sys.stderr)
        return EXIT_FAILED
    return 0
