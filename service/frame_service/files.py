"""Files that survive a power cut: written completely or not at all.

New content goes into a hidden file next to the target, is flushed to the disk and then
renamed over the target. Callers on the write-protected system open the write window first.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from . import journal

COPY_CHUNK = 256 * 1024


def remove(path: Path) -> bool:
    """Delete a file. Return whether it was removed.

    That it is already gone is no error (cleaning up often does not know how far the
    interrupted work came). Any other failure is reported.
    """
    try:
        path.unlink()
    except OSError as error:
        journal.note("remove file", error, missing_ok=True)
        return False
    return True


def usable(path: Path) -> bool:
    """Tell whether a file exists and is not empty (a power cut can leave empty files)."""
    try:
        return path.stat().st_size > 0
    except OSError:
        return False


def sync_directory(directory: Path) -> None:
    """Flush a directory entry so that a rename survives a power cut."""
    try:
        descriptor = os.open(directory, os.O_RDONLY)
    except OSError as error:
        journal.note("sync directory", error)
        return
    try:
        os.fsync(descriptor)
    except OSError as error:
        journal.note("sync directory", error)
    finally:
        os.close(descriptor)


def temporary_name(path: Path, suffix: str = ".new") -> Path:
    """Return the name of a temporary file next to `path`: hidden and unique per writer."""
    return path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}{suffix}")


def write_atomic(path: Path, content: str | bytes, mode: int = 0o644) -> None:
    """Replace a file so that afterwards either the old or the new one is there completely.

    Writers running side by side do not disturb each other (each has its own temporary file).
    """
    data = content.encode("utf-8") if isinstance(content, str) else content
    temporary = temporary_name(path)
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(descriptor, "wb") as file:
            os.fchmod(file.fileno(), mode)
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    except BaseException:
        remove(temporary)
        raise
    sync_directory(path.parent)


def copy_into_place(source: Path, target: Path) -> None:
    """Copy a finished file to its place without ever leaving half a file there."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = temporary_name(target, ".tmp")
    try:
        with source.open("rb") as reading, temporary.open("wb") as writing:
            shutil.copyfileobj(reading, writing, COPY_CHUNK)
            writing.flush()
            os.fsync(writing.fileno())
        temporary.replace(target)
    except BaseException:
        remove(temporary)
        raise
    sync_directory(target.parent)


# What reading a damaged JSON file raises: no file to read, no JSON, or JSON nested deeper
# than Python goes (RecursionError).
UNREADABLE = (OSError, ValueError, RecursionError)


def read_json_object(path: Path) -> dict[str, Any]:
    """Return the content of a JSON file as a dict, {} if it is missing or unreadable."""
    try:
        with path.open(encoding="utf-8") as file:
            content = json.load(file)
    except UNREADABLE as error:
        journal.note(f"read {path.name}", error, missing_ok=True)
        return {}
    return dict(content) if isinstance(content, dict) else {}


def read_json_document(path: Path) -> dict[str, Any] | None:
    """Return the content of a JSON file that holds what the user chose, None if it is damaged.

    Unlike `read_json_object`, only a missing file counts as empty ({}). A file that cannot
    be read, holds no JSON or no object is damaged: it must not be taken for an empty one
    and overwritten with defaults (`set_aside`).
    """
    try:
        with path.open(encoding="utf-8") as file:
            content = json.load(file)
    except FileNotFoundError:
        return {}
    except UNREADABLE as error:
        journal.note(f"read {path.name}", error)
        return None
    return dict(content) if isinstance(content, dict) else None


def set_aside(path: Path) -> Path | None:
    """Rename a damaged file to `<name>.damaged-<time>` next to it. Return the new path.

    None if the file is gone already. Raises OSError if it cannot be renamed: then it must
    not be overwritten either.
    """
    target = path.with_name(f"{path.name}.damaged-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        path.rename(target)
    except FileNotFoundError:
        return None
    sync_directory(path.parent)
    return target
