"""The data directory of the first version, brought into the layout of today.

Renamed: `fotos` -> `photos`, `eingang` -> `incoming`, `orte.json` -> `place-names.json`,
`orte-abfragen.json` -> `place-requests.json`, `letztes-update` -> `last-update`. The
metadata files of the uploaded photos get the keys of today. The shrunk copies in the image
cache get the names of today: version 1 made them from the absolute path of a photo, today
they are made from its name in the library, which does not depend on where the photos lie.
Nothing is shrunk again and no caption is lost.

Every step can be repeated. What concerns the photos is done (again) while `fotos` is there
or the settings are not converted yet: `fotos` is renamed last of it, and a device that
only ever showed a card has no such directory.

Temporary files a power cut left behind had the suffix `.neu`. The tidying of today
(`photos/store.py`) looks for `.new`, so they are removed here.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path

from ..paths import Paths
from ..photos.cache import copy_name
from ..photos.library import INTERNAL, PhotoLibrary
from . import disk
from .old_settings import CARD, INTERNAL_PHOTOS

RENAMED_FILES = {
    "orte.json": "place-names.json",
    "orte-abfragen.json": "place-requests.json",
    "letztes-update": "last-update",
}
RENAMED_DIRECTORIES = {"eingang": "incoming"}
OLD_PHOTOS = "fotos"
METADATA_KEYS = {"zeit": "taken", "ort_hand": "place", "datum_hand": "date"}
VARIANTS = ("", "k", "t")
# Holds the old mount point of the card while the copies of its photos still have old names.
CARD_MARKER = "legacy-card-names"
OLD_TEMPORARY_SUFFIX = ".neu"
WRITTEN_DIRECTORIES = (OLD_PHOTOS, "photos", "thumbs", "meta", "cache", "plugin-kept")
Named = tuple[str, str, Path]  # name of today, absolute path in version 1, the file


def pending(data: Path) -> bool:
    """Tell whether the data directory still has a name of the first version in it."""
    old = (OLD_PHOTOS, *RENAMED_FILES, *RENAMED_DIRECTORIES)
    return any(os.path.lexists(data / name) for name in old)


def _move_directory(old: Path, new: Path, report: list[str]) -> None:
    """Rename a directory. If the new one exists already, move into it what it lacks."""
    if not old.is_dir():
        return
    if not new.exists():
        disk.rename(old, new)
        report.append(f"{old.name}/ is now {new.name}/")
        return
    for entry in sorted(old.iterdir()):
        if not os.path.lexists(new / entry.name):
            disk.rename(entry, new / entry.name)
    if any(old.iterdir()):
        report.append(f"{old.name}/ is kept: {new.name}/ has files of the same names")
    else:
        disk.remove_directory(old)
        report.append(f"{old.name}/ went into {new.name}/")


def _rename_file(old: Path, new: Path, report: list[str]) -> None:
    if not old.is_file():
        return
    if new.exists():
        disk.remove(old)  # the frame has written a newer one since
        report.append(f"{old.name} removed: {new.name} is newer")
    else:
        disk.rename(old, new)
        report.append(f"{old.name} is now {new.name}")


def _rekey_metadata(directory: Path) -> int:
    """Give the metadata files the keys of today. Return how many were rewritten."""
    rewritten = 0
    for path in sorted(directory.glob("*.json")) if directory.is_dir() else ():
        content = disk.read_json_object(path)
        if content is None or not METADATA_KEYS.keys() & content.keys():
            continue
        renamed = {METADATA_KEYS.get(key, key): value for key, value in content.items()}
        disk.write(path, json.dumps(renamed, ensure_ascii=False))
        rewritten += 1
    return rewritten


def rename_copies(cache: Path, photos: Iterable[Named]) -> int:
    """Give the shrunk copies of the photos their names of today. Return how many were renamed."""
    renamed = 0
    for name, old_path, file in photos:
        try:
            status = file.stat()
        except OSError:
            continue  # gone since it was listed: it has no copy worth keeping
        for variant in VARIANTS:
            old = cache / copy_name(old_path, status, variant)
            if old.is_file():
                disk.rename(old, cache / copy_name(name, status, variant))
                renamed += 1
    return renamed


def card_photos(library: PhotoLibrary, old_root: str) -> list[Named]:
    """Return the photos of the card with the paths they had under the old mount point."""
    found = []
    for photo in library.read_card():
        name = library.name(photo)
        found.append((name, f"{old_root}/{name.partition(':')[2]}", Path(photo[1])))
    return found


def _internal_photos(directory: Path, library: PhotoLibrary) -> list[Named]:
    return [
        (f"{INTERNAL}:{name}", f"{INTERNAL_PHOTOS}/{name}", directory / name)
        for name in library.internal_names()
    ]


def _convert_photos(paths: Paths, report: list[str]) -> None:
    """Do everything that concerns the photos. Renaming `fotos` completes it."""
    data = paths.data
    library = PhotoLibrary(data / OLD_PHOTOS, paths.card, paths.card_version_file)
    rewritten = _rekey_metadata(paths.metadata)
    cache = paths.image_cache
    renamed = rename_copies(cache, _internal_photos(data / OLD_PHOTOS, library))
    on_card = card_photos(library, CARD)
    if on_card:
        renamed += rename_copies(cache, on_card)
    elif cache.is_dir() and any(cache.iterdir()):
        # The card is not in (at the first start it is mounted later): `finish_card` does it.
        disk.write(data / CARD_MARKER, CARD + "\n")
        report.append("image cache: the copies of the card's photos are renamed once it is read")
    report.append(f"metadata: {rewritten} file(s) rewritten, image cache: {renamed} copies renamed")
    _move_directory(data / OLD_PHOTOS, paths.internal_photos, report)


def _remove_old_temporary_files(paths: Paths, report: list[str]) -> None:
    """Remove what an interrupted write of an older version left behind."""
    folders = [paths.configuration, paths.data]
    folders += [paths.data / name for name in WRITTEN_DIRECTORIES]
    removed = 0
    for folder in folders:
        for path in sorted(folder.glob(f"*{OLD_TEMPORARY_SUFFIX}")) if folder.is_dir() else ():
            if path.is_file() and not path.is_symlink():
                disk.remove(path)
                removed += 1
    if removed:
        report.append(f"{removed} unfinished file(s) of an interrupted write removed")


def convert(paths: Paths, settings_pending: bool) -> list[str]:
    """Bring the data directory into the layout of today. Return what was done.

    `settings_pending`: the settings of the first version are not converted yet.
    """
    report: list[str] = []
    data = paths.data
    _remove_old_temporary_files(paths, report)
    if settings_pending or (data / OLD_PHOTOS).is_dir():
        _convert_photos(paths, report)
    for old, new in RENAMED_DIRECTORIES.items():
        _move_directory(data / old, data / new, report)
    for old, new in RENAMED_FILES.items():
        _rename_file(data / old, data / new, report)
    return report
