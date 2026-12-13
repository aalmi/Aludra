"""Small HTTP client for talking to the service under test."""

from __future__ import annotations

import http.client
import json
import socket
from pathlib import Path
from typing import Any

JSON_HEADERS = {"Content-Type": "application/json"}


class Client:
    """Sends requests to the service on a given port.

    With `token_file` (the file the service writes the token of the display to) every request
    says it comes from the display, as the native display on the device does. With `cookie`
    (`frame_device=<token>`) it comes from a paired browser. With neither, from a stranger.
    """

    def __init__(self, port: int, token_file: Path | None = None, cookie: str = "") -> None:
        """Remember the port. Every request opens its own connection."""
        self.port = port
        self.authority = f"127.0.0.1:{port}"
        self.token_file = token_file
        self.cookie = cookie
        self._token = ""

    def identity(self) -> dict[str, str]:
        """Return the header that names the display or the paired browser, {} for a stranger."""
        if self.cookie:
            return {"Cookie": self.cookie}
        if self.token_file is None:
            return {}
        if not self._token:
            self._token = self.token_file.read_text(encoding="ascii").strip()
        return {"Authorization": f"Bearer {self._token}"}

    def identity_line(self) -> bytes:
        """Return the header line that names the display, b"" for a stranger."""
        return b"".join(f"{name}: {value}\r\n".encode() for name, value in self.identity().items())

    def stranger(self) -> Client:
        """Return a client for the same service that is not the display."""
        return Client(self.port)

    def paired(self, user_agent: str = "Mozilla/5.0 (iPhone)") -> Client:
        """Pair a new browser with the code the display shows. Return a client for it.

        Called on the client of the display, which reads the code from the state.
        """
        browser = self.stranger()
        browser.post("/api/v2/pairing/start", {})
        code = self.state()["pairing"]["code"]
        body = json.dumps({"code": code}).encode()
        headers = {**JSON_HEADERS, "User-Agent": user_agent}
        status, answered, _ = browser.request("POST", "/api/v2/pairing", body, headers)
        if status != 200:  # noqa: PLR2004 - HTTP OK
            raise AssertionError(f"pairing failed with {status}")
        return Client(self.port, cookie=answered["Set-Cookie"].split(";")[0])

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        host: str | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        """Send one request with full control over the Host header."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        all_headers = {"Host": host or self.authority, **self.identity(), **(headers or {})}
        if body is not None and "Content-Length" not in all_headers:
            all_headers["Content-Length"] = str(len(body))
        connection.putrequest(method, path, skip_host=True)
        for name, value in all_headers.items():
            connection.putheader(name, value)
        connection.endheaders(body)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, dict(response.getheaders()), data

    def get(self, path: str) -> tuple[int, Any, str]:
        """GET a path. Returns status, body (parsed when JSON) and content type."""
        status, headers, data = self.request("GET", path)
        return status, _decoded(headers, data), headers.get("Content-Type", "")

    def post(
        self, path: str, payload: Any, headers: dict[str, str] | None = None
    ) -> tuple[int, Any]:
        """POST a JSON payload. Returns status and the parsed answer."""
        body = json.dumps(payload).encode()
        status, answer_headers, data = self.request(
            "POST", path, body, {**JSON_HEADERS, **(headers or {})}
        )
        return status, _decoded(answer_headers, data)

    def state(self) -> dict[str, Any]:
        """Return the service state (GET /api/v2/state)."""
        state: dict[str, Any] = self.get("/api/v2/state")[1]
        return state

    def raw(self, data: bytes, wait: float = 3.0) -> bytes:
        """Send raw bytes. Return what arrives until the peer closes or `wait` seconds pass.

        The header that names the display goes behind the first line of `data`. A timeout is
        marked with <<zeit>>, a reset connection with <<abbruch>>.
        """
        first, separator, rest = data.partition(b"\r\n")
        data = first + separator + self.identity_line() + rest if separator else data
        answer = b""
        with socket.create_connection(("127.0.0.1", self.port)) as connection:
            connection.sendall(data)
            connection.settimeout(wait)
            try:
                while True:
                    chunk = connection.recv(65536)
                    if not chunk:
                        break
                    answer += chunk
            except socket.timeout:
                answer += b"<<zeit>>"
            except ConnectionError:
                answer += b"<<abbruch>>"
        return answer


def _decoded(headers: dict[str, str], data: bytes) -> Any:
    if headers.get("Content-Type", "").startswith("application/json"):
        return json.loads(data)
    return data
