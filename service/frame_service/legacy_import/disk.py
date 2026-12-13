"""The only ways in which the import changes the disk.

No file is ever modified in place: content is written to a new file that is renamed over its
target (`files.write_atomic`), everything else is a rename or a removal of a directory
entry. Nothing here changes the mode, owner or time of an existing file. The import can
therefore run on a copy of the old directories made of hard links (`cp -al`) without
touching the original, and a power cut at any moment leaves every file either old or new.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import files, journal


def read(path: Path) -> str | None:
    """Return the text of a file, None if there is no such file.

    Any other failure raises OSError: the import must not take a file it cannot read for
    an empty one, write defaults in its place and remove it.
    """
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        return None


def read_json_object(path: Path) -> dict[str, Any] | None:
    """Return the content of a JSON file as a dict, None if it is missing or holds none.

    What is no JSON was nothing to the first version either, and is reported. Raises
    OSError if the file is there and cannot be read.
    """
    text = read(path)
    if text is None:
        return None
    try:
        content = json.loads(text)
    except (ValueError, RecursionError) as error:  # RecursionError: nested deeper than Python goes
        journal.note(f"import of the first version: {path.name}", error)
        return None
    return dict(content) if isinstance(content, dict) else None


def holds_json_object(path: Path) -> bool:
    """Tell whether a file holds a JSON object (False also when it is gone)."""
    try:
        text = read(path)
        return text is not None and isinstance(json.loads(text), dict)
    except (OSError, ValueError, RecursionError):
        return False


def set_aside(path: Path) -> Path | None:
    """Rename a damaged file to `<name>.damaged-<time>` (`files.set_aside`), None if gone."""
    return files.set_aside(path)


def write(path: Path, content: str, mode: int = 0o644) -> None:
    """Put `content` at `path` through a new file. The directory is created if missing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    files.write_atomic(path, content, mode)


def rename(old: Path, new: Path) -> None:
    """Give a file or directory its new name (atomic, replaces a file of that name)."""
    old.rename(new)
    files.sync_directory(new.parent)


def remove(path: Path) -> None:
    """Remove the directory entry of a file."""
    path.unlink()
    files.sync_directory(path.parent)


def remove_directory(path: Path) -> None:
    """Remove an empty directory."""
    path.rmdir()
    files.sync_directory(path.parent)
