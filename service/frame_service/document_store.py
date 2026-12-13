"""A JSON document in memory and on disk, changed by one writer at a time.

The files the frame keeps what the user chose in (`settings.py`, `secret_store.py`,
`pairing/devices.py`) are such documents. A change is written completely or not at all.

A damaged file (unreadable, no JSON object) is not taken for an empty one: the defaults apply
until the first change, and before that change writes, the damaged file is renamed aside
(`settings.json.damaged-<time>`), so that what it held can still be rescued by hand.
`damaged()` names it for the state.
"""

from __future__ import annotations

import copy
import json
import os
import stat
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from . import files, journal
from .write_window import WriteWindow

Document = dict[str, Any]
Mutation = Callable[[Document], Optional[Document]]
Listener = Callable[[Document, Document], None]
Shape = Callable[[Document], Document]


def encoded(document: Document) -> str:
    """Return the text a document is stored as."""
    return json.dumps(document, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


class DocumentStore:
    """The document in memory and on disk. `change` is the only way to alter it."""

    def __init__(self, path: Path, window: WriteWindow, mode: int, shape: Shape) -> None:
        """Create the store. The file is read on first use.

        `shape` turns whatever the file holds, or a change leaves, into a valid document:
        every section there, every value of the expected kind.
        """
        self._path = path
        self._window = window
        self._mode = mode
        self._shape = shape
        self._cache_lock = threading.Lock()
        self._change_lock = threading.Lock()  # one read-change-write at a time
        self._document: Document | None = None
        self._listeners: list[Listener] = []
        self._damaged = ""

    def subscribe(self, listener: Listener) -> None:
        """Call `listener(old, new)` after every change that altered the document."""
        self._listeners.append(listener)

    def get(self) -> Document:
        """Return the document (a copy)."""
        with self._cache_lock:
            return copy.deepcopy(self._loaded())

    def damaged(self) -> str:
        """Return the name of the damaged file, '' if the file was fine.

        Before the first change that is the file itself, afterwards the copy it was renamed to.
        """
        with self._cache_lock:
            self._loaded()
            return self._damaged

    def _loaded(self) -> Document:
        """Return the document, read on first use. Called under the cache lock."""
        if self._document is None:
            self._document = self._shape(self._read())
        return self._document

    def _read(self) -> Document:
        stored = files.read_json_document(self._path)
        if stored is not None:
            return stored
        self._damaged = self._path.name
        journal.log(f"{self._path.name} is damaged: defaults apply, the file is kept aside")
        return {}

    def _set_aside(self) -> None:
        """Rename the damaged file before it would be overwritten (called in the window)."""
        with self._cache_lock:
            if self._damaged != self._path.name:
                return
        kept = files.set_aside(self._path)
        with self._cache_lock:
            self._damaged = kept.name if kept else ""
        if kept:
            journal.log(f"{self._path.name} was damaged and is kept as {kept.name}")

    def close_mode(self) -> None:
        """Give the file its mode if it is more open, as an older version wrote it.

        The system is opened for writing only then. A file of the right mode (or none) is left
        alone. A failure is reported, not raised: the next change writes the mode as well.

        The file is written anew with its content, never changed in place: after the
        migration of a device it is a second name of the file of the old state
        (`migration/aludra_migrate/data.py`), and the mode belongs to the file, not to the
        name. A `chmod` would change the old state, which has to stay as it was.
        """
        try:
            found = os.lstat(self._path)
        except OSError as error:
            journal.note(f"look at {self._path.name}", error, missing_ok=True)
            return
        if not stat.S_ISREG(found.st_mode) or stat.S_IMODE(found.st_mode) & ~self._mode == 0:
            return
        try:
            with self._change_lock, self._window:
                files.write_atomic(self._path, self._path.read_bytes(), self._mode)
        except OSError as error:
            journal.note(f"close {self._path.name}", error)
            return
        journal.log(f"{self._path.name} was readable for others, mode {self._mode:o} now")

    def change(self, mutation: Mutation) -> tuple[Document, Document]:
        """Let `mutation` alter a copy of the document (or return a new one) and store it.

        Written is only what differs, completely or not at all. Returns (before, after).
        """
        with self._change_lock:
            old = self.get()
            draft = copy.deepcopy(old)
            new = self._shape(mutation(draft) or draft)
            if new != old:
                with self._window:
                    self._path.parent.mkdir(parents=True, exist_ok=True)
                    self._set_aside()
                    files.write_atomic(self._path, encoded(new), self._mode)
                with self._cache_lock:
                    self._document = copy.deepcopy(new)
        if new != old:
            for listener in self._listeners:
                listener(old, new)
        return old, new
