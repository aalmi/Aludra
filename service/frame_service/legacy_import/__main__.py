"""Run the import without the service: `python3 -m frame_service.legacy_import`.

For the migration of a device: the directories can be named, so that the import works on
a copy. Prints what was done. Ends with a message on the error output and status 1 if a
step failed (the run can be repeated).
"""

from __future__ import annotations

import argparse
import dataclasses
import sys
from pathlib import Path

from ..paths import Paths
from ..write_window import WriteWindow
from . import run


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python3 -m frame_service.legacy_import",
        description="Import the settings and data of the first version, once and in place.",
    )
    for name, text in (
        ("configuration", "directory of the settings (default: the one of the device)"),
        ("data", "data directory (default: the one of the device)"),
        ("card", "where the photo card is mounted now (default: the mount point of the device)"),
        ("plugins", "directory of the bundled plugins (default: the installed ones)"),
    ):
        parser.add_argument(f"--{name}", type=Path, metavar="DIR", help=text)
    return parser.parse_args()


def main() -> int:
    """Run the import for the directories named on the command line. Return the exit status."""
    arguments = _arguments()
    named = {
        "configuration": arguments.configuration,
        "data": arguments.data,
        "card": arguments.card,
        "builtin_plugins": arguments.plugins,
    }
    chosen = {key: path for key, path in named.items() if path is not None}
    paths = dataclasses.replace(Paths.from_environment(), **chosen)
    try:
        # The caller has made the directories writable. Nothing is remounted here.
        report = run(paths, WriteWindow(False))
    except OSError as error:
        print(f"legacy import failed: {error}", file=sys.stderr)
        return 1
    if not report:
        print("legacy import: nothing to import")
    return 0


if __name__ == "__main__":
    sys.exit(main())
