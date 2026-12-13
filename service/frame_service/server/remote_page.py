"""Delivery of the page for phone and computer (`remote/page`) and of its files.

The document is never cached. Everything it loads carries the version of the files in its
address (`/remote/<version>/...`) and may be kept for good. The version is a digest of the
contents of the files, so a file changed without a change of size or time (an image build
sets every time to that of its commit) still gets a new address. After an update the
document names new addresses, so nothing old is used. The document may only load from the
frame itself and runs no inline code (Content-Security-Policy). It is the one HTML file the
frame hands out.
"""

from __future__ import annotations

import hashlib
import threading
import time
from pathlib import Path

from .. import journal
from .http import NOT_FOUND, PUBLIC, Request, Route, route

INDEX = "index.html"
VERSION_MARK = b"@version@"
VERSION_DIGITS = 12
CHECK_INTERVAL_S = 2
FONT_DIRECTORY = "fonts/"
KEPT_FOR_GOOD = "public, max-age=31536000, immutable"
REVALIDATED = "no-cache"
WEEK = "max-age=604800"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ttf": "font/ttf",
}
SECURITY_POLICY = "; ".join(
    (
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self'",
        "font-src 'self'",
        "connect-src 'self'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    )
)
DOCUMENT_HEADERS = (
    ("Content-Security-Policy", SECURITY_POLICY),
    ("Referrer-Policy", "no-referrer"),
)


class RemotePage:
    """The files of the page and the version their addresses carry."""

    def __init__(self, root: Path, fonts: Path) -> None:
        """Remember where the page and the fonts lie. Nothing is read until asked."""
        self._root = root
        self._fonts = fonts
        self._lock = threading.Lock()
        self._known: tuple[float, str] = (0.0, "")
        self._listed: list[tuple[str, int, int]] = []

    def _listing(self) -> list[tuple[str, int, int]]:
        """Return name, size and time of every file a browser can get."""
        found = []
        for directory in (self._root, self._fonts):
            for path in sorted(directory.rglob("*")):
                if path.is_file() and path.suffix in CONTENT_TYPES:
                    status = path.stat()
                    found.append((str(path), status.st_size, status.st_mtime_ns))
        return found

    def _digest(self, listing: list[tuple[str, int, int]]) -> str:
        """Return the version of the files of a listing: a digest of their names and contents.

        The names count from the folder of the page (or of the fonts), not from the root of the
        system: the same files give the same version wherever they lie.
        """
        digest = hashlib.sha256()
        for name, _size, _time in listing:
            path = Path(name)
            base = self._root if path.is_relative_to(self._root) else self._fonts
            content = hashlib.sha256(path.read_bytes()).digest()
            digest.update(str(path.relative_to(base)).encode() + b"\0" + content)
        return digest.hexdigest()[:VERSION_DIGITS]

    def version(self) -> str:
        """Return a name for the present state of the files. It changes when one of them does.

        The files are read only when their listing changed (or at the first call): on the
        device they change with an update, which restarts the service.
        """
        with self._lock:
            checked_at, version = self._known
            if not version or time.monotonic() - checked_at > CHECK_INTERVAL_S:
                try:
                    listing = self._listing()
                    if listing != self._listed or not version:
                        version = self._digest(listing)
                        self._listed = listing
                except OSError as error:
                    journal.note("files of the remote page", error)
                    version = hashlib.sha256(str(time.time()).encode()).hexdigest()[:VERSION_DIGITS]
                    self._listed = []
                self._known = (time.monotonic(), version)
            return version

    def document(self) -> bytes:
        """Return the document with the current version in the addresses it names."""
        content = (self._root / INDEX).read_bytes()
        return content.replace(VERSION_MARK, self.version().encode())

    def file(self, name: str) -> Path | None:
        """Return the file behind a name below `/remote/<version>/`, or None.

        `name` has been checked by the route: path parts of plain characters, no dots at
        the start of a part. Fonts lie in a directory of their own (shared with the display).
        """
        if name.startswith(FONT_DIRECTORY):
            path = self._fonts / name[len(FONT_DIRECTORY) :]
        else:
            path = self._root / name
        # No HTML: only the document comes with the policy (get_document).
        known = path.suffix in CONTENT_TYPES and path.suffix != ".html"
        return path if known and path.is_file() else None


def get_document(request: Request) -> None:
    """GET /: the page for phone and computer."""
    try:
        document = request.app.remote.document()
    except OSError as error:
        journal.note("remote page", error)
        request.send_error_json(404, "not_found", NOT_FOUND)
        return
    request.send_bytes(
        document, CONTENT_TYPES[".html"], cache=REVALIDATED, headers=DOCUMENT_HEADERS
    )


def get_file(request: Request, version: str, name: str) -> None:
    """GET /remote/<version>/<name>: a file of the page. Kept for good under its version."""
    remote = request.app.remote
    path = remote.file(name)
    if path is None:
        request.send_error_json(404, "not_found", NOT_FOUND)
        return
    # An address of another version (a page loaded before an update) gets today's file, uncached.
    cache = KEPT_FOR_GOOD if version == remote.version() else REVALIDATED
    request.send_file(path, CONTENT_TYPES[path.suffix], cache)


def get_favicon(request: Request) -> None:
    """GET /favicon.ico: browsers ask on their own. Without an answer they log an error."""
    request.send_empty(204, WEEK)


PART = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
ROUTES: list[Route] = [
    route("GET", r"/", get_document, access=PUBLIC),
    route("GET", r"/favicon\.ico", get_favicon, access=PUBLIC),
    route(
        "GET",
        rf"/remote/([0-9a-f]{{{VERSION_DIGITS}}})/((?:{PART}/){{0,3}}{PART})",
        get_file,
        access=PUBLIC,
    ),
]
