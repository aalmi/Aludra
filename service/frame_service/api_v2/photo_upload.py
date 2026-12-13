"""Adding a photo: `POST /api/v2/photos`.

The body is the image file itself, not JSON. A foreign page cannot send it: the content
type asked for here is one a browser only sends after asking the service (CORS), and the
service never answers that question.

The system is writable while the body arrives, so the body may not take arbitrarily long:
it has to keep to a lowest average speed (`too_slow`). The limit per read alone (30 s) would
let a paired device that sends a byte now and then keep the system writable for days.
"""

from __future__ import annotations

import os
import re
import socket
import threading
import time
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from .. import files, journal
from ..paths import MEBIBYTE
from ..photos.library import INTERNAL
from ..photos.upload_room import NoRoomError
from ..photos.uploads import NotStoredError
from ..server.http import NOT_UNDERSTOOD, Request, Route, route

UPLOAD_CHUNK = 256 * 1024
# The lowest average speed of an upload, counted from GRACE_S after its start: a phone in a
# weak Wi-Fi still brings a multiple of it, and the root stays writable for minutes, not hours.
# The page stops by itself after 30 s without progress.
MIN_BYTES_PER_S = 64 * 1024
GRACE_S = 60.0
BODY_TYPE = "application/octet-stream"
NAME_MAX = 200
EMPTY_FILE = "Die Datei ist leer."
TOO_LARGE = "Die Datei ist zu groß (höchstens {megabytes} MB)."
DISK_FULL = "Der interne Speicher ist voll."
NO_IMAGE = "Diese Datei ließ sich nicht als Bild lesen."
NOT_STORED = "Das Foto ließ sich gerade nicht speichern."


def too_slow(received: int, seconds: float) -> bool:
    """Tell whether an upload with `received` bytes after `seconds` is below the lowest speed."""
    return received < (seconds - GRACE_S) * MIN_BYTES_PER_S


def _copy(
    request: Request, target: Path, length: int, clock: Callable[[], float] = time.monotonic
) -> None:
    """Write the body to `target`. Raises socket.timeout once it arrives too slowly."""
    started = clock()
    remaining = length
    with target.open("wb") as file:
        while remaining > 0:
            # `read1` returns what one read of the connection brought, so the speed is
            # looked at every 30 s at the latest, not only after a full piece.
            chunk = request.rfile.read1(min(remaining, UPLOAD_CHUNK))
            if not chunk:
                raise ConnectionError("connection closed in the middle of an upload")
            file.write(chunk)
            remaining -= len(chunk)
            if remaining and too_slow(length - remaining, clock() - started):
                raise socket.timeout("an upload arrived too slowly")


def _take_in(request: Request, name: str, length: int) -> str | None:
    """Read the body into a file of its own and store it. The file is removed in any case."""
    app = request.app
    # the name from outside only lends its ending and, tidied, a part of the new name
    suffix = re.sub(r"[^a-z0-9]", "", Path(name).suffix.lower())[:5] or "jpg"
    incoming = app.paths.incoming
    received = incoming / f"upload-{os.getpid()}-{threading.get_ident()}.{suffix}"
    try:
        # The window is open while the body arrives, not while it is converted (minutes on
        # a large picture): the conversions open it only to store what they made.
        with app.window:
            incoming.mkdir(parents=True, exist_ok=True)
            _copy(request, received, length)
        stored: str | None = app.photos.store_upload(received, name)
    finally:
        with app.window:
            files.remove(received)
    return stored


def receive(request: Request, name: str) -> str | None:
    """Take in the body as an image file and store it. Return its name, None if it is no image.

    Refuses (and leaves the handler) before anything is read if the body is empty, too
    large or would not leave enough room on the device, counting the uploads still arriving.
    """
    app = request.app
    limits = app.paths.limits
    length = request.content_length()
    if length == 0:
        request.reject(400, "empty_file", EMPTY_FILE)
    if length > limits.upload_max_bytes:
        megabytes = limits.upload_max_bytes // MEBIBYTE
        request.reject(413, "too_large", TOO_LARGE.format(megabytes=megabytes), max_mb=megabytes)
    try:
        # Room is kept for this upload until it is stored: others arriving meanwhile are
        # checked against what is left, not against the same free space.
        with app.photos.upload_room.reserved(length):
            stored = _take_in(request, name, length)
    except NoRoomError:
        request.reject(507, "storage_full", DISK_FULL)
    if stored:
        app.status.forget()
    return stored


def post_photo(request: Request) -> None:
    """POST /api/v2/photos?name=: add one photo. The body is the image file.

    A caption is not taken here: `place` and `date` in the address, as a page
    loaded before sends them, are left out.
    """
    if request.headers.get_content_type() != BODY_TYPE:
        request.reject(415, "unsupported_type", NOT_UNDERSTOOD)
    query = parse_qs(urlsplit(request.path).query, keep_blank_values=True)
    name = query.get("name", ["photo"])[0].replace("\x00", "")[:NAME_MAX] or "photo"
    try:
        stored = receive(request, name)
    except NotStoredError as error:
        journal.note("store upload", error)
        request.send_error_json(500, "store_failed", NOT_STORED)
        return
    if not stored:
        request.send_error_json(415, "not_an_image", NO_IMAGE)
        return
    request.app.state.touch()
    photo = (INTERNAL, str(request.app.paths.internal_photos / stored))
    request.send_json({"id": request.app.photos.library.photo_id(photo)})


ROUTES: list[Route] = [route("POST", r"/api/v2/photos", post_photo)]
