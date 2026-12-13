"""The time zone of the device: which ones there are, and setting one.

The zone is a core setting (`time_zone`, default `Europe/Berlin`). On the device it is applied
where every program reads it, `/etc/localtime` (a link into `/usr/share/zoneinfo`) and
`/etc/timezone`, inside the write window: the system is write-protected. A sealed system
(docs/updates.md) cannot be written at all: there both are links into the data area
(`ZONE_FOLDER`), and the zone is written where they point. The service itself reads the zone
anew at once (`time.tzset`), the display when its state names another zone, each data part
when it starts. In test mode nothing of the system is touched: the zone goes to `TZ` of the
service, which hands it on to the data parts.

The zones on offer are those of `zone.tab` of the time zone database (one per region and city,
without the old aliases). Without that file, all names Python finds.
"""

from __future__ import annotations

import functools
import os
import time
import zoneinfo
from pathlib import Path

from .. import files, journal
from ..paths import ZONE_FOLDER
from ..write_window import WriteWindow

DEFAULT = "Europe/Berlin"
LOCALTIME = Path("/etc/localtime")
TIMEZONE_FILE = Path("/etc/timezone")
TABLE = "zone.tab"
COLUMNS = 3  # country, coordinates, name, and optionally a fourth, a comment
# The regions of the database that hold places. `Etc`, `posix` and the old aliases do not.
REGIONS = (
    "Africa",
    "America",
    "Antarctica",
    "Arctic",
    "Asia",
    "Atlantic",
    "Australia",
    "Europe",
    "Indian",
    "Pacific",
)


@functools.lru_cache(maxsize=1)
def zones() -> tuple[str, ...]:
    """Return the names of the zones on offer, sorted (read once)."""
    for directory in zoneinfo.TZPATH:
        try:
            lines = (Path(directory) / TABLE).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        rows = (line.split("\t") for line in lines if not line.startswith("#"))
        names = {row[2] for row in rows if len(row) >= COLUMNS}
        if DEFAULT in names:
            return tuple(sorted(names))
    found = zoneinfo.available_timezones()
    return tuple(sorted(name for name in found if name.split("/", 1)[0] in REGIONS))


def is_zone(value: object) -> bool:
    """Tell whether a value names a zone on offer."""
    return isinstance(value, str) and value in zones()


def current() -> str:
    """Return the zone the device runs in, as far as it can be told ('' if not)."""
    named = os.environ.get("TZ", "").lstrip(":")
    if named:
        return named
    try:
        target = str(LOCALTIME.resolve())
    except OSError:
        return ""
    return target.split("zoneinfo/", 1)[1] if "zoneinfo/" in target else ""


class TimeZone:
    """Applies the chosen zone to the device."""

    def __init__(self, test: bool, window: WriteWindow) -> None:
        """Create the control. In test mode the system is left alone."""
        self._test = test
        self._window = window

    def apply(self, name: str) -> None:
        """Make `name` the zone of the device, if it is not already. A failure is noted."""
        if not is_zone(name) or current() == name:
            return
        if self._test:
            os.environ["TZ"] = name
        else:
            try:
                with self._window:
                    _link(_written(LOCALTIME), Path("/usr/share/zoneinfo") / name)
                    files.write_atomic(_written(TIMEZONE_FILE), name + "\n")
            except OSError as error:
                journal.note(f"time zone {name}", error)
                return
        time.tzset()
        journal.log(f"time zone is now {name}")


def _written(path: Path) -> Path:
    """Return where the zone for `path` is written: the path, or the data area it links to."""
    try:
        target = path.readlink()
    except OSError:
        return path  # a file of its own, or none yet
    if target.parent != ZONE_FOLDER:
        return path  # the link names the zone itself
    target.parent.mkdir(mode=0o755, exist_ok=True)  # a new or reset data area has none yet
    return target


def _link(path: Path, target: Path) -> None:
    """Point the link at `path` to `target` in one step: never a moment without it."""
    temporary = files.temporary_name(path)
    files.remove(temporary)  # left by a writer that died, symlink_to refuses an existing name
    temporary.symlink_to(target)
    try:
        temporary.replace(path)
    except BaseException:
        files.remove(temporary)
        raise
    files.sync_directory(path.parent)
