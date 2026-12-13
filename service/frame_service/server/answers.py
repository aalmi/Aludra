"""The answers of a request: complete ones with a body, JSON, errors, and those without a body.

Every answer names its type and forbids guessing another one, is never cached unless the
route says so, and notes that the request has been answered (`answered`): after that an
unexpected error can no longer be told to the peer.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler
from typing import Any

# On every answer: a browser takes the type as given and never guesses another one, so that
# a file a plugin stored cannot be run as a script or a page.
NO_SNIFFING = ("X-Content-Type-Options", "nosniff")


class Answers(BaseHTTPRequestHandler):
    """The `send_*` methods of a request (`http.Request` adds the checks and the dispatch)."""

    server_version = "Aludra"
    protocol_version = "HTTP/1.1"
    answered = False

    def send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = 200,
        cache: str = "no-store",
        headers: tuple[tuple[str, str], ...] = (),
    ) -> None:
        """Send a complete answer."""
        self.answered = True
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header(*NO_SNIFFING)
        for name, value in headers:
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def send_json(
        self, content: Any, status: int = 200, headers: tuple[tuple[str, str], ...] = ()
    ) -> None:
        """Send JSON (UTF-8, never cached)."""
        data = json.dumps(content, ensure_ascii=False).encode("utf-8")
        self.send_bytes(data, "application/json", status, headers=headers)

    def send_error_json(self, status: int, code: str, message: str | None, **values: Any) -> None:
        """Send an error. The connection stays usable.

        `message` is a sentence for the user, or None where the surface chooses it by `code`
        (docs/translations.md). `values` go into the error beside them.
        """
        self.send_json({"error": {"code": code, "message": message, **values}}, status)

    def send_empty(self, status: int, cache: str = "no-store") -> None:
        """Send an answer without a body (204, 304)."""
        self.answered = True
        self.send_response(status)
        self.send_header("Cache-Control", cache)
        self.end_headers()
