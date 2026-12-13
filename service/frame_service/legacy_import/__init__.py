"""The one-time import of what a device of the first version (or of the rebuild so far) holds.

Before: `einstellungen.txt`, `frame.json`, `aktien.json`, `wlan.txt` in the configuration
directory, German names in the data directory. After: `settings.json`, `secrets.json` and
the data layout of today (`old_settings.py`, `old_data.py` say what becomes what). The
service runs the import when it starts, before it reads anything. `python3 -m
frame_service.legacy_import` runs it without the service.

Safe to interrupt and to repeat at any point:

1. The data directory first. Every step is a rename or a rewrite of one small file through
   a new file, and can be done again (`old_data.py`).
2. `secrets.json`, then `settings.json`, each written completely or not at all, both made
   from the old files alone. `settings.json` is the mark of completion: while it is
   missing, a run begins again and arrives at the same content.
3. Only then are the old files removed. A run that finds `settings.json` next to old files
   was interrupted here and just removes them.

No file is modified in place (`disk.py`), so the import may run on a hard-link copy of the
old directories. A device without files of the first version is left alone.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .. import journal
from ..card_files import parse_key_value
from ..document_store import encoded
from ..paths import Paths
from ..photos.library import PhotoLibrary
from ..plugins.catalog import read_catalog
from ..write_window import WriteWindow
from . import disk, old_data, old_settings

OLD_SETTINGS, OLD_FRAME, OLD_STOCKS, OLD_WIFI = (
    "einstellungen.txt",
    "frame.json",
    "aktien.json",
    "wlan.txt",
)
OLD_FILES = (OLD_SETTINGS, OLD_FRAME, OLD_STOCKS, OLD_WIFI)
SECRETS_MODE, SETTINGS_MODE = 0o600, 0o600
# Pause before a failed import at the start of the service ends it (systemd starts it again):
# a reason in the journal once a minute instead of a remount of the system every 5 s. Shorter
# than the watchdog of aludra.service.
RETRY_PAUSE_S = 60


def _old_files(configuration: Path) -> list[Path]:
    return [configuration / name for name in OLD_FILES if (configuration / name).is_file()]


def _secret_keys(paths: Paths) -> dict[str, set[str]]:
    """Return per plugin of this device the keys of its settings of type `secret`."""
    catalog = read_catalog(paths.builtin_plugins, paths.user_plugins)
    return {
        entry.id: {spec.key for spec in entry.manifest.settings if spec.type == "secret"}
        for entry in catalog.values()
        if entry.manifest is not None
    }


def _documents(paths: Paths) -> tuple[dict[str, Any], dict[str, Any]]:
    """Read the old files and return (settings document, secrets).

    Raises OSError if one of them is there and cannot be read.
    """
    folder = paths.configuration
    lines = disk.read(folder / OLD_SETTINGS)
    frame = disk.read_json_object(folder / OLD_FRAME)
    # Without `frame.json` the device ran nothing but version 1, whose widgets were set up
    # by the text file alone: one that never wrote the file showed them as version 1 began.
    values = parse_key_value(lines) if lines is not None else ({} if frame is None else None)
    document, secrets = old_settings.converted(
        values,
        frame or {},
        disk.read_json_object(folder / OLD_STOCKS) or {},
        parse_key_value(disk.read(folder / OLD_WIFI) or ""),
    )
    old_settings.separated(document, secrets, _secret_keys(paths))
    return document, secrets


def _convert_settings(paths: Paths, old: list[Path]) -> list[str]:
    """Write the two files of today from the old ones, then remove those."""
    report = []
    if not paths.settings_file.exists():
        document, secrets = _documents(paths)
        disk.write(paths.secrets_file, encoded(secrets), SECRETS_MODE)
        disk.write(paths.settings_file, encoded(document), SETTINGS_MODE)
        names = ", ".join(path.name for path in old)
        report.append(f"{paths.settings_file.name} and {paths.secrets_file.name} made from {names}")
    for path in old:
        if path.suffix == ".json" and not disk.holds_json_object(path):
            # Counted as missing above. What it held may still be rescued by hand.
            kept = disk.set_aside(path)
            report.append(f"{path.name} held no JSON object, kept as {kept.name if kept else '-'}")
            continue
        disk.remove(path)
        report.append(f"{path.name} removed")
    return report


def run(paths: Paths, window: WriteWindow) -> list[str]:
    """Import what is left of the first version. Return what was done, one line per step.

    Does nothing (and opens nothing) on a device without such files. Raises OSError if a
    step fails. Everything done until then stays valid and the next run continues.
    """
    old = _old_files(paths.configuration)
    if not old and not old_data.pending(paths.data):
        return []
    with window:
        report = old_data.convert(paths, bool(old) and not paths.settings_file.exists())
        if old:
            report += _convert_settings(paths, old)
    for line in report:
        journal.log(f"import of the first version: {line}")
    return report


def run_at_start(paths: Paths, window: WriteWindow) -> list[str]:
    """Run the import as the service starts. A failure is told and ends the start after a pause.

    The service must not run on without it: a setting changed meanwhile would write
    `settings.json`, the mark that the import is complete, and the old files would be
    removed unread at the next start.
    """
    try:
        return run(paths, window)
    except OSError as error:
        journal.log(
            f"import of the first version failed ({error}): the old files stay as they are,"
            f" and the service starts again in {RETRY_PAUSE_S} s"
        )
        time.sleep(RETRY_PAUSE_S)
        raise


def finish_card(paths: Paths, library: PhotoLibrary, window: WriteWindow) -> None:
    """Rename the shrunk copies of the card's photos, once, when the card has been read.

    The import leaves a marker if the card was not in. Until this has run, the copies of
    its photos made by the first version would not be found and be made again.
    """
    marker = paths.data / old_data.CARD_MARKER
    try:
        old_root = marker.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return  # no marker: nothing is left to do (the usual case)
    except OSError as error:
        journal.note("import of the first version: marker of the card", error)
        return  # tried again when the card is read next
    photos = old_data.card_photos(library, old_root)
    if not photos:
        return  # no card yet
    with window:
        renamed = old_data.rename_copies(paths.image_cache, photos)
        disk.remove(marker)
    journal.log(f"import of the first version: image cache: {renamed} copies of the card renamed")
