"""The HTTP layer: answers, checks, limits and dispatch.

A request is checked for its origin first, then handed to the route that matches its path.
Every read and write has a time limit. The head of a request and a JSON body also have one as
a whole, so that a client sending a byte now and then cannot hold a thread for hours. Every
body has a size limit. A request that is refused gets a clear answer and its connection is
closed.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import socket
import socketserver
import stat
import sys
import time
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Callable
from urllib.parse import parse_qs, urlsplit

from .. import journal
from ..pairing.callers import Caller
from . import access, bodies, heads
from .answers import NO_SNIFFING, Answers
from .slots import Slots

if TYPE_CHECKING:
    from ..app import App

SOCKET_TIMEOUT_S = 30
DRAIN_S = 3
FILE_CHUNK = 256 * 1024
NOT_UNDERSTOOD = "Diese Anfrage versteht Aludra nicht."
NOT_FOUND = "Das gibt es im Gerät nicht."
FOREIGN = "Anfrage von fremder Seite abgelehnt."
FAILED = "Das hat gerade nicht geklappt."
UNREADABLE = "Diese Datei ist nicht lesbar."
LOCAL_ONLY = "Das zeigt Aludra nur auf dem eigenen Bildschirm."
ROOT, API = "/", "/api/v2/"
# Who may take a route: anyone (the page itself, pairing), the display and paired devices, or
# the display alone.
PUBLIC, PAIRED, DISPLAY = "public", "paired", "display"


def open_regular(path: Path) -> BinaryIO:
    """Open a file for reading without following a link. OSError unless it is a regular file.

    The service runs as root and delivers files from directories others can write to (the
    card, the files of a plugin's data part). Checking a path first and opening it afterwards
    leaves a moment to swap the file for a link, so the check is made on what was opened: the
    last part of the path must not be a link (O_NOFOLLOW), and the open file must be a regular
    one. O_NONBLOCK keeps a named pipe from making the request wait for a writer.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError(f"no regular file: {path}")
        return os.fdopen(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


class Answered(Exception):  # noqa: N818 - not an error: the request has been answered already
    """Raised to leave a handler once the answer is sent."""


@dataclass(frozen=True)
class Route:
    """One way through the API: method, pattern of the whole path, and what answers it.

    `handler(request, *groups)` gets the groups of the pattern. With `json` the body is
    read and checked first and handed over as the last argument. `access` says who may take
    the route: PUBLIC, PAIRED or DISPLAY.
    """

    method: str
    pattern: re.Pattern[str]
    handler: Callable[..., None]
    json: bool = False
    access: str = PAIRED


def route(
    method: str,
    pattern: str,
    handler: Callable[..., None],
    json: bool = False,
    access: str = PAIRED,
) -> Route:
    """Build a route from a pattern text (it must match the whole path)."""
    return Route(method, re.compile(pattern), handler, json, access)


class Request(Answers):
    """One connection. The handlers of the routes use its `send_*` and `read_*` methods."""

    server: Server
    # Per read and write: a hanging client frees its thread. The head of a request has a
    # limit of its own as a whole (`slots.HEAD_S`), a JSON body `body_s`.
    timeout = SOCKET_TIMEOUT_S
    body_s = bodies.JSON_BODY_S

    @property
    def app(self) -> App:
        """Return the service this request belongs to."""
        return self.server.app

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Keep no access log: surfaces ask every few seconds and the journal is in memory."""

    # ----- answers (more in answers.py) -----
    def reject(self, status: int, code: str, message: str | None, **values: Any) -> None:
        """Send an error (with `values` beside the code), close the connection and leave.

        A rest of the request that was not read must not be taken for the next request.
        """
        self.close_connection = True
        self.drain = True
        self.send_error_json(status, code, message, **values)
        raise Answered

    def send_file(
        self,
        path: Path,
        content_type: str,
        cache: str = "max-age=600",
        headers: tuple[tuple[str, str], ...] = (),
    ) -> None:
        """Send a file in pieces. 404 if it cannot be read or is no regular file."""
        try:
            file = open_regular(path)
        except OSError:
            self.send_error_json(404, "unreadable", UNREADABLE)
            return
        with file:
            size = os.fstat(file.fileno()).st_size
            self.answered = True
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", cache)
            self.send_header(*NO_SNIFFING)
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self._copy(file, size)

    def _copy(self, file: Any, size: int) -> None:
        remaining = size
        while remaining > 0:
            chunk = file.read(min(remaining, FILE_CHUNK))
            if not chunk:  # the file became shorter on the way: the answer cannot be saved
                self.close_connection = True
                return
            self.wfile.write(chunk)
            remaining -= len(chunk)

    # ----- checks -----
    def _check_origin(self) -> None:
        host, origin = self.headers.get("Host"), self.headers.get("Origin")
        found = access.verdict(self.command, host, origin, self.server.own_names.get())
        if found == access.FOREIGN_ORIGIN:
            self.reject(403, "foreign_origin", FOREIGN)
        if found != access.FOREIGN_NAME:
            return
        port = self.server.server_address[1]
        own = str(self.connection.getsockname()[0]) + ("" if port == 80 else f":{port}")  # noqa: PLR2004 - default port
        if self.command == "GET" and self.route_path == ROOT:
            # called under an unknown name (given by the router): send on to the address
            self.close_connection = True
            location = (("Location", f"http://{own}{ROOT}"),)
            self.send_bytes(b"", "text/plain", 302, headers=location)
            raise Answered
        hint = f"Bitte Aludra über http://aludra.local oder http://{own} aufrufen."
        self.reject(403, "foreign_name", hint)

    def content_length(self) -> int:
        """Return the length of the body. Refuses requests without a usable one."""
        if self.headers.get("Transfer-Encoding"):
            self.reject(411, "length_required", NOT_UNDERSTOOD)
        # Digits only: `int` would also read "+2", "2_0" and digits of other scripts.
        length = self.headers.get("Content-Length", "0").strip()
        if not (length.isascii() and length.isdigit()):
            self.reject(400, "bad_request", NOT_UNDERSTOOD)
        return int(length)

    def read_json(self, wanted: str = PAIRED) -> dict[str, Any]:
        """Read the body as a JSON object. `wanted` is who may take the route (PUBLIC ...).

        Only `application/json` is accepted: a foreign page cannot send that without
        asking the service first (CORS), and the service never answers that question. Anyone
        in the network may send to a PUBLIC route, so its body may only be small.
        """
        if self.headers.get_content_type() != "application/json":
            self.reject(415, "unsupported_type", NOT_UNDERSTOOD)
        length = self.content_length()
        limits = self.app.paths.limits
        if length > (bodies.PUBLIC_JSON_MAX_BYTES if wanted == PUBLIC else limits.json_max_bytes):
            self.reject(413, "too_large", NOT_UNDERSTOOD)
        raw = bodies.read_json_body(self, length)
        try:
            content = json.loads(raw or b"{}")
            # "\ud800" alone is JSON but no text a file or an answer can hold (ValueError).
            json.dumps(content, ensure_ascii=False).encode()
        except (ValueError, RecursionError):  # RecursionError: nested deeper than Python goes
            content = None
        if not isinstance(content, dict):
            self.send_error_json(400, "bad_request", NOT_UNDERSTOOD)
            raise Answered
        return content

    def query(self, name: str, longest: int) -> str:
        """Return a parameter of the query string, stripped and cut to `longest` characters."""
        return parse_qs(urlsplit(self.path).query).get(name, [""])[0].strip()[:longest]

    def _check_access(self, wanted: str) -> None:
        """Refuse an asker who may not take the route: 401 if unpaired, 403 if not the display."""
        if wanted == PAIRED and not self.caller.is_paired:
            self.reject(401, "not_paired", None)
        if wanted == DISPLAY and not self.caller.is_display:
            self.reject(403, "local_only", LOCAL_ONLY)

    # ----- the place of the connection (slots.py) -----
    def handle_one_request(self) -> None:
        """Read and answer one request. Until its head is complete, the connection waits.

        The head is read through a reader that counts it (`heads.py`). The body has limits of
        its own and is read from the connection as before.
        """
        self.server.slots.waiting(self.connection)
        self.body_file = self.rfile
        self.rfile = heads.HeadReader(self.body_file)
        try:
            super().handle_one_request()  # a connection pushed out reads its end and is closed
        except heads.HeadTooLargeError:
            self.requestline, self.command = "", ""
            self.send_error(431)
            self._drain()  # the rest of the head: unread, the peer would see an abort
        finally:
            self.rfile = self.body_file

    def parse_request(self) -> bool:
        """Read the head of the request. Afterwards the connection is no longer pushed out."""
        try:
            complete = super().parse_request()
        finally:
            self.rfile = self.body_file
        self.server.slots.answering(self.connection)
        return complete

    def send_error(
        self,
        code: int,
        message: str | None = None,  # noqa: ARG002 - signature set by base class
        explain: str | None = None,  # noqa: ARG002 - signature set by base class
    ) -> None:
        """Answer what the base class refuses (a head it cannot read, a method) like the API.

        Until the first line is understood the base class takes the request for HTTP/0.9,
        whose answers have neither status nor headers. The refusal is sent with both.
        """
        self.close_connection = True
        self.request_version = ""
        self.send_error_json(code, "bad_request", NOT_UNDERSTOOD)

    # ----- dispatch -----
    def _dispatch(self) -> None:
        for candidate in self.server.routes:
            found = candidate.pattern.fullmatch(self.route_path)
            if found and candidate.method == self.command:
                self._check_access(candidate.access)
                body = [self.read_json(candidate.access)] if candidate.json else []
                arguments = [*found.groups(), *body]
                candidate.handler(self, *arguments)
                return
        if self.route_path.startswith(API):
            self._check_access(PAIRED)  # a stranger does not learn which ways there are
        if self.command == "GET":
            self.send_error_json(404, "not_found", NOT_FOUND)
        else:
            self.reject(404, "not_found", NOT_FOUND)

    def _handle(self) -> None:
        self.answered = self.drain = False
        self.route_path = self.path.split("?")[0]
        try:
            self.caller: Caller = self.app.pairing.identify(self.client_address[0], self.headers)
            if not self.caller.is_paired:
                # before any refusal: the rest a refused stranger sends is taken in (_drain),
                # and that must not hold a place against others either
                self.server.slots.answering_stranger(self.connection)
            self._check_origin()
            self._dispatch()
        except Answered:
            return
        except (ConnectionError, socket.timeout):
            self.close_connection = True  # the peer is gone or too slow: nothing left to say
        except Exception:  # noqa: BLE001 - the last line of defence of a request: log, answer 500
            journal.trace(f"error at {self.command} {self.route_path}")
            self.close_connection = True
            if not self.answered:
                # the peer may be gone, the real error is in the journal already
                with contextlib.suppress(OSError):
                    self.send_error_json(500, "internal", FAILED)

    def _drain(self) -> None:
        """After a refusal: close the sending side and take in what the peer has sent already.

        If the connection were closed at once, the browser would see a broken connection
        instead of the error (for example "the file is too large").
        """
        with contextlib.suppress(OSError):  # the peer is gone or sends nothing more: done
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(0.5)
            end = time.monotonic() + DRAIN_S
            while time.monotonic() < end and self.connection.recv(65536):
                continue

    def do_GET(self) -> None:  # noqa: N802 - name set by base class
        """Answer a GET request."""
        self._handle()
        headers = self.headers
        if headers.get("Content-Length", "0").strip() != "0" or "Transfer-Encoding" in headers:
            # No GET here has a body: unread, it would be taken for the next request.
            self.close_connection = self.drain = True
        if self.drain:
            self._drain()

    def do_POST(self) -> None:  # noqa: N802 - name set by base class
        """Answer a POST request."""
        self._handle()
        if self.drain:
            self._drain()


class Server(ThreadingHTTPServer):
    """The web server of the service."""

    request_queue_size = 32
    daemon_threads = True

    def __init__(self, address: tuple[str, int], app: App, routes: list[Route]) -> None:
        """Bind the port and remember the service and its routes."""
        self.app = app
        self.routes = routes
        self.own_names = access.OwnNames(None if app.paths.test else access.published_name)
        self.slots = Slots()
        super().__init__(address, Request)
        app.supervisor.start("connection sweep", self.slots.sweep)

    def process_request(self, request: Any, client_address: Any) -> None:
        """Answer in a thread of its own, if the connection gets a place (slots.py)."""
        if not self.slots.take(request, str(client_address[0])):
            self.shutdown_request(request)  # the asker tries again, as after a lost connection
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.give_back(request)  # no thread started: nothing else will free the place
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        """Answer one connection, then free its place."""
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.give_back(request)

    def server_bind(self) -> None:
        """Bind without the name lookup of HTTPServer.server_bind (socket.getfqdn).

        If no name service answers at boot, the start would hang until its time limit.
        Nobody needs the name here.
        """
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = str(self.server_address[0]), self.server_address[1]

    def handle_error(self, _request: Any, client_address: Any) -> None:
        """Report errors outside of handlers. Broken connections are everyday life."""
        if not isinstance(sys.exc_info()[1], (ConnectionError, socket.timeout)):
            journal.trace(f"error at a request from {client_address[0]}")
