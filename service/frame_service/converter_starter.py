"""Locks itself in and then becomes the image converter (ffmpeg or ffprobe).

Usage: python3 -I -S converter_starter.py <uid> <gid> <directory to hide> ... -- <command> ...

The service (root on the device) starts this file for every picture (`photos/ffmpeg.py`). It
confines itself with the same code as the starter of a data part (`frame_runner.confinement`):
namespaces of its own for network, mounts, processes and SysV memory, an empty read-only file
system over every hidden directory, every other mount read-only, then the converter user
without groups and with `no_new_privs`. Nothing is bound back and nothing is writable: the
converter gets its picture and its output as open files, and those stay usable. Then the
process becomes the command (the limits of `prlimit`, then ffmpeg), as process 1 of its
namespace: whatever it starts ends with it.

Standard input is a Unix socket of the service. Through it the confined process sends a
handle on itself (a pidfd), with which the service ends the namespace after every run. The
command gets an empty standard input in its place.

If a step fails nothing is converted: the starter ends with status 4 and says why.
"""

from __future__ import annotations

import os
import sys

EXIT_NOT_CONFINED, EXIT_USAGE = 4, 64
ACCOUNT_ARGUMENTS = 2  # uid and gid come first
HANDLE = 0  # standard input: the socket the handle on the confined process goes through
# `runner` holds the package `frame_runner` and nothing else (as for plugin_runner.py).
# No `pathlib` here either: it would cost more to import than all the rest of the start.
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "runner"))  # noqa: PTH118, PTH120

from frame_runner import confinement  # noqa: E402 - found through the line above


def main() -> int:
    """Confine this process and become the command. It returns only when that failed."""
    arguments = sys.argv[1:]
    cut = arguments.index("--") if "--" in arguments else -1
    if cut < ACCOUNT_ARGUMENTS or cut == len(arguments) - 1:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    command = arguments[cut + 1 :]
    try:
        account = (int(arguments[0]), int(arguments[1]))
        nothing = os.open(os.devnull, os.O_RDONLY)
        confinement.enter(arguments[ACCOUNT_ARGUMENTS:cut], [], [], account, HANDLE)
        os.dup2(nothing, HANDLE)  # the command reads nothing: the socket is closed by now
        os.execv(command[0], command)  # noqa: S606 - an argument list, no shell, the service chose it
    except (confinement.ConfinementError, OSError, ValueError) as error:
        print(f"converter not started confined: {error}", file=sys.stderr)
    return EXIT_NOT_CONFINED


if __name__ == "__main__":
    sys.exit(main())
