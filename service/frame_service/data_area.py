"""The data area: everything of the device that changes at runtime, below one directory.

Settings, secrets (with the Wi-Fi networks), photos, what plugins keep and the records that
outlive a restart lie below `paths.DATA`, so that the system beside it can be read-only and be
replaced as a whole (docs/updates.md). Until then `settings.json` and
`secrets.json` lay in `/etc/aludra`. This module moves them, and whatever else lies there,
into `configuration/` of the data area, once, before anything reads them:
`aludra-data.service` before the units of the device, and the service at its start, should
the unit not have run (a program put onto a device by hand).

Safe to interrupt and to repeat at every step. Each file is copied completely or not at all
(`files.write_atomic`, same mode), and only then is the old one removed. A run that finds both
with the same content was interrupted in between and removes the old one. Both with different
contents cannot come from this move. The new file stays, the old one is kept beside it as
`<name>.old-<time>`. Nothing is renamed across the two places: on the device they are mounts of
their own (`etc-aludra.mount`, `srv-aludra.mount`), and rename(2) does not cross mounts.
"""

from __future__ import annotations

import os
import stat
import sys
import time
from pathlib import Path

from . import files, journal
from .paths import Paths
from .write_window import WriteWindow, window_needed

FOLDER_MODE = 0o700
FSTAB = Path("/etc/fstab")
# Pause before a failed move at the start of the service ends it (systemd starts it again): a
# reason in the journal once a minute, not a remount of the system every 5 s.
RETRY_PAUSE_S = 60


def pending(paths: Paths) -> list[Path]:
    """Return the files still in the old place of the settings, sorted, [] if there are none.

    Only regular files: what else may lie there (a link, a folder) is not of the service.
    """
    try:
        entries = sorted(paths.old_configuration.iterdir())
    except FileNotFoundError:
        return []
    return [entry for entry in entries if stat.S_ISREG(entry.lstat().st_mode)]


def _move(source: Path, folder: Path) -> str:
    """Bring one file into `folder`, completely or not at all. Return what was done."""
    target = folder / source.name
    content = source.read_bytes()
    mode = stat.S_IMODE(source.lstat().st_mode)
    done = f"{source.name} moved"
    try:
        there = target.read_bytes()
    except FileNotFoundError:
        files.write_atomic(target, content, mode)
    else:
        if there != content:
            kept = target.with_name(f"{target.name}.old-{time.strftime('%Y%m%d-%H%M%S')}")
            files.write_atomic(kept, content, mode)
            done = f"{source.name} differs from the one on the data area, kept as {kept.name}"
    source.unlink()
    files.sync_directory(source.parent)
    return done


def _folder(paths: Paths) -> None:
    """Make the folder of the settings on the data area if it is missing, for root alone."""
    if paths.configuration.is_dir():
        return
    paths.configuration.mkdir(parents=True, exist_ok=True)
    os.chmod(paths.configuration, FOLDER_MODE)  # noqa: PTH101 - the umask does not narrow it
    files.sync_directory(paths.configuration.parent)


def migrate(paths: Paths, window: WriteWindow) -> list[str]:
    """Move what is left in the old place of the settings. Return one line per step.

    Does nothing (and opens nothing) when nothing is left and the folder is there. Raises
    OSError if a step fails. What was done until then stays valid and the next run continues.
    """
    left = pending(paths)
    if not left and paths.configuration.is_dir():
        return []
    with window:
        _folder(paths)
        report = [_move(source, paths.configuration) for source in left]
    for line in report:
        journal.log(f"data area: {line}")
    return report


def run_at_start(paths: Paths, window: WriteWindow) -> list[str]:
    """Move the settings as the service starts. A failure is told and ends the start after a pause.

    The service must not start on defaults while its settings still lie in the old place: a
    change would write a new `settings.json` beside them.
    """
    try:
        return migrate(paths, window)
    except OSError as error:
        journal.log(
            f"data area: the settings could not be moved ({error}), they stay where they are,"
            f" and the service starts again in {RETRY_PAUSE_S} s"
        )
        time.sleep(RETRY_PAUSE_S)
        raise


def main() -> int:
    """Move the settings as `aludra-data.service` does. Return the exit status."""
    paths = Paths.from_environment()
    window = WriteWindow(not paths.test and window_needed(FSTAB, paths.data))
    try:
        migrate(paths, window)
    except OSError as error:
        print(f"data area: the settings could not be moved: {error}", file=sys.stderr)
        return 1
    finally:
        window.close_now()
    return 0


if __name__ == "__main__":
    sys.exit(main())
