"""Routes of API version 2 for the photos kept in the device: captions by hand and deleting.

Photos on the card are never changed. Adding a photo is in `photo_upload`. A caption is
set for the photos named, never for all of them at once.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..photos.calendar_day import calendar_day
from ..photos.library import INTERNAL
from ..photos.uploads import PLACE_MAX
from ..server.http import NOT_UNDERSTOOD, Request, Route, route
from ..settings import CONTROL_CHARACTERS

MAX_IDS = 1000
ID_MAX = 40
BAD_CAPTION = "Ort oder Datum passen nicht."


def _chosen_names(request: Request, body: dict[str, Any]) -> list[object] | None:
    """Return the file names of the uploaded photos `ids` names, None after answering 400.

    Ids of photos on the card and unknown ids name nothing.
    """
    library = request.app.photos.library
    ids = body.get("ids")
    if not isinstance(ids, list) or len(ids) > MAX_IDS:
        ids = None
    if ids is None or not all(isinstance(entry, str) and len(entry) <= ID_MAX for entry in ids):
        request.send_error_json(400, "bad_request", NOT_UNDERSTOOD)
        return None
    found = (library.find(identifier) for identifier in ids)
    return [Path(photo[1]).name for photo in found if photo and photo[0] == INTERNAL]


def _valid_place(place: str) -> bool:
    return len(place) <= PLACE_MAX and not CONTROL_CHARACTERS.search(place)


def _valid_date(date: str) -> bool:
    return not date or calendar_day(date) is not None


def _valid_part(value: Any, valid: Callable[[str], bool]) -> bool:
    """Tell whether one part of a caption is a valid text, or None for "leave it as it is"."""
    return value is None or (isinstance(value, str) and valid(value))


def post_caption(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/photos/caption: set place and date of the uploaded photos named.

    '' (or a missing key) removes a part, null leaves it as each photo has it.
    """
    place, date = body.get("place", ""), body.get("date", "")
    if not (_valid_part(place, _valid_place) and _valid_part(date, _valid_date)):
        request.send_error_json(400, "invalid_caption", BAD_CAPTION)
        return
    names = _chosen_names(request, body)
    if names is None:
        return
    captioned = request.app.photos.label(names, place, date)
    request.app.state.touch()
    request.send_json({"captioned": captioned})


def post_delete(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/photos/delete: delete the uploaded photos named, or all of them."""
    if body.get("all") is True:
        names: list[object] | None = list(request.app.photos.library.internal_names())
    else:
        names = _chosen_names(request, body)
    if names is None:
        return
    deleted = request.app.photos.delete(names)
    request.app.status.forget()
    request.app.state.touch()
    request.send_json({"deleted": deleted})


ROUTES: list[Route] = [
    route("POST", r"/api/v2/photos/caption", post_caption, json=True),
    route("POST", r"/api/v2/photos/delete", post_delete, json=True),
]
