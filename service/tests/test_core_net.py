"""Requests of the core (`frame_service/net.py`): addresses, redirects, the time limit."""

from __future__ import annotations

import http.server
import threading
import time
import unittest
import urllib.error
from typing import Any

from service.frame_service import net


class Source(http.server.BaseHTTPRequestHandler):
    """Sends `/away` elsewhere and answers `/target` with JSON. Notes every path it is asked."""

    asked: list[str] = []  # noqa: RUF012 - one list per test, set in setUp

    def do_GET(self) -> None:
        """Answer the paths."""
        Source.asked.append(self.path)
        if self.path in ("/slow-head", "/slow-body"):
            self.trickle(self.path == "/slow-head")
            return
        if self.path == "/away":
            self.send_response(302)
            self.send_header("Location", "/target")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b'{"reached": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def trickle(self, head: bool) -> None:
        """Send a byte of the head or of the body every 0.2 s, for 20 s. Stop if the asker went."""
        try:
            if head:
                self.wfile.write(b"HTTP/1.1 200 OK\r\n")
            else:
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
            for _ in range(100):
                self.wfile.write(b"X" if head else b" ")
                self.wfile.flush()
                time.sleep(0.2)
        except OSError:
            return  # the core gave up, as it should

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Write nothing."""


class Requests(unittest.TestCase):
    """A request of the core goes to the address it names and nowhere else."""

    def setUp(self) -> None:
        Source.asked = []
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Source)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{server.server_address[1]}"

    def test_answer_of_the_source(self) -> None:
        self.assertEqual(net.get_json(self.base + "/target"), {"reached": True})

    def test_a_redirect_is_not_followed(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as caught:
            net.get_json(self.base + "/away")
        self.assertEqual(caught.exception.code, 302)
        self.assertEqual(Source.asked, ["/away"], "the address it points to is never asked")

    def test_the_time_limit_holds_for_the_whole_request(self) -> None:
        for path in ("/slow-head", "/slow-body"):
            started = time.monotonic()
            with self.assertRaises(TimeoutError, msg=path):
                net.get_json(self.base + path, timeout_s=1)
            self.assertLess(time.monotonic() - started, 15, f"{path}: not 20 s of trickling")

    def test_an_answer_beyond_the_limit(self) -> None:
        with self.assertRaises(ValueError):
            net.get_json(self.base + "/target", limit_bytes=5)

    def test_only_encrypted_addresses_beyond_this_machine(self) -> None:
        for address in ("http://example.org/x", "ftp://127.0.0.1/x", "file:///etc/passwd"):
            with self.assertRaises(ValueError, msg=address):
                net.get_json(address)


if __name__ == "__main__":
    unittest.main()
