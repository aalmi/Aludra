"""Routes of API version 2 for the photos: the list, the pictures and what one photo shows."""

from __future__ import annotations

from typing import Any

from .. import journal
from ..photos.images import MIME_TYPES
from ..photos.library import INTERNAL, Photo
from ..photos.store import FULL, SMALL, THUMBNAIL
from ..server.http import NOT_FOUND, UNREADABLE, Request, Route, route

PAGE_DEFAULT, PAGE_MAX = 100, 500
PHOTO_ID = r"([0-9a-f]{16,40})"


def _whole_number(text: str, default: int, highest: int) -> int:
    return min(highest, int(text)) if text.isascii() and text.isdigit() else default


def _photo_entry(request: Request, photo: Photo) -> dict[str, Any] | None:
    details = request.app.photos.details
    try:
        identifier = request.app.photos.library.photo_id(photo)
    except OSError as error:
        journal.note("photo list", error, missing_ok=True)  # removed while listing
        return None
    caption = details.caption(photo, wait_s=0)
    size = details.size(photo)
    return {
        "id": identifier,
        "taken": caption.moment(),
        "day": caption.day(),
        "place": caption.place or None,
        "width": size[0] if size else None,
        "height": size[1] if size else None,
        "source": "internal" if photo[0] == INTERNAL else "card",
    }


def get_photos(request: Request) -> None:
    """GET /api/v2/photos?offset=&limit=: one page of the photo list."""
    current = request.app.photos.library.state()
    offset = _whole_number(request.query("offset", 9), 0, len(current.photos))
    limit = _whole_number(request.query("limit", 9), PAGE_DEFAULT, PAGE_MAX)
    page = [_photo_entry(request, photo) for photo in current.photos[offset : offset + limit]]
    request.send_json(
        {
            "total": len(current.photos),
            "offset": offset,
            "photos": [entry for entry in page if entry is not None],
        }
    )


def get_photo_image(request: Request, identifier: str) -> None:
    """GET /api/v2/photos/<id>/image?size=full|card|thumb: the picture in the wanted size."""
    size = request.query("size", 5) or FULL
    photo = request.app.photos.library.find(identifier)
    if photo is None or size not in (FULL, SMALL, THUMBNAIL):
        request.send_error_json(404, "not_found", NOT_FOUND)
        return
    try:
        path = request.app.photos.image_file(photo, size)
    except OSError:
        path = None  # the photo has just gone
    if path is None:
        request.send_error_json(404, "unreadable", UNREADABLE)
        return
    request.send_file(path, MIME_TYPES.get(path.suffix.lower(), "image/jpeg"))


def get_photo(request: Request, identifier: str) -> None:
    """GET /api/v2/photos/<id>: time, place, position and main colours of one photo.

    What a plugin may know about the photo that is showing.
    """
    app = request.app
    photo = app.photos.library.find(identifier)
    described = app.photo_access.described(photo) if photo else None
    if described is None:
        request.send_error_json(404, "unknown_photo", NOT_FOUND)
        return
    request.send_json(described)


ROUTES: list[Route] = [
    route("GET", r"/api/v2/photos", get_photos),
    route("GET", rf"/api/v2/photos/{PHOTO_ID}/image", get_photo_image),
    route("GET", rf"/api/v2/photos/{PHOTO_ID}", get_photo),
]
