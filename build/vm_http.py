"""A web server for the VM of build/vm_update.py that answers range requests, as GitHub does.

RAUC streams a bundle over HTTP (it reads the parts it needs with range requests, through NBD in
the kernel of the device) and fetches for an adaptive update only the blocks the slots of the
device do not hold already. The server counts what it sent: that is what an update would fetch.
The VM reaches it at 10.0.2.2 (the network of QEMU), nothing outside the container does.
"""

from __future__ import annotations

import http.server
import re
import socketserver
import threading
from pathlib import Path

RANGE = re.compile(r"bytes=(\d+)-(\d*)$")
PARTIAL = 206
CHUNK = 1024 * 1024


class Counted(http.server.ThreadingHTTPServer):
    """The server, with the bytes it sent and the requests it answered."""

    folder: Path
    sent = 0
    requests = 0

    def server_bind(self) -> None:
        """Bind without asking the name service for the name of the host (seconds on a Mac)."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = str(self.server_address[0]), self.server_address[1]


class RangeHandler(http.server.BaseHTTPRequestHandler):
    """GET and HEAD of the files of one folder, whole or a range of bytes."""

    server: Counted

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 # the name of the base
        """Say nothing: the VM asks thousands of times."""

    def do_HEAD(self) -> None:
        """Answer the size of a file."""
        self.answer(body=False)

    def do_GET(self) -> None:
        """Answer a file or a part of it."""
        self.answer(body=True)

    def answer(self, body: bool) -> None:
        """Send the file named by the path, or the range asked for."""
        path = self.server.folder / Path(self.path.split("?")[0]).name
        if not path.is_file():
            self.send_error(404)
            return
        size = path.stat().st_size
        first, last = 0, size - 1
        asked = RANGE.match(self.headers.get("Range", ""))
        if asked:
            first = int(asked.group(1))
            last = min(int(asked.group(2) or last), size - 1)
            self.send_response(PARTIAL)
            self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        else:
            self.send_response(200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(last - first + 1))
        self.end_headers()
        self.server.requests += 1
        if body:
            self.send_part(path, first, last - first + 1)

    def send_part(self, path: Path, first: int, length: int) -> None:
        """Send `length` bytes of the file from `first` on, and count them."""
        with path.open("rb") as file:
            file.seek(first)
            while length > 0:
                chunk = file.read(min(CHUNK, length))
                if not chunk:
                    return
                # Counted before the write: a client that has all of it sees it counted.
                self.server.sent += len(chunk)
                self.wfile.write(chunk)
                length -= len(chunk)


def serve(folder: Path, port: int) -> Counted:
    """Serve the folder on this port in the background. Return the server."""
    server = Counted(("0.0.0.0", port), RangeHandler)  # noqa: S104 # QEMU's network reaches it there
    server.folder = folder
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
