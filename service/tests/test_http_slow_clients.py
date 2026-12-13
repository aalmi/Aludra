"""Clients that stop in the middle: nothing of them stays behind, and nobody else waits.

The time limit of a connection is 30 seconds per read and write, and 15 seconds for the whole
head of a request. The last test waits for both and for two signs of life of the event
stream, so this file takes about a minute.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

from service.frame_service.server.slots import HEAD_S
from service.tests.api_support import ApiCase
from tests.lib.waiting import wait_until

JPEG_START = b"\xff\xd8\xff"
UPLOAD_TYPE = {"Content-Type": "application/octet-stream"}
QUIET_S = 62


class UploadCase(ApiCase):
    """Uploads sent piece by piece over a socket of the test."""

    def incoming(self) -> list[Path]:
        """Return the temporary files of uploads that are in progress."""
        data = self.stack.data_dir
        return [*(data / "data/incoming").glob("*"), *(data / "run").glob("upload-*")]

    def begin_upload(self, name: str, announced: int, sent: int) -> socket.socket:
        """Announce a photo of `announced` bytes and send only the first `sent` of them."""
        connection = socket.create_connection(("127.0.0.1", self.client.port))
        self.addCleanup(connection.close)
        head = (
            f"POST /api/v2/photos?name={name} HTTP/1.1\r\nHost: {self.client.authority}\r\n"
            f"Content-Type: application/octet-stream\r\nContent-Length: {announced}\r\n"
        )
        end = self.client.identity_line() + b"\r\n"
        connection.sendall(head.encode() + end + JPEG_START + b"A" * sent)
        return connection

    def upload(self, name: str) -> tuple[int, Any]:
        photo = (self.stack.data_dir / "card/bild1.jpg").read_bytes()
        path = f"/api/v2/photos?name={name}"
        status, _, data = self.client.request("POST", path, photo, UPLOAD_TYPE)
        return status, json.loads(data)


class InterruptedUploadTest(UploadCase):
    """An upload that breaks off leaves no file, and uploads side by side do not collide."""

    def test_aborted_upload_leaves_nothing(self) -> None:
        connection = self.begin_upload("abbruch.jpg", announced=5_000_000, sent=700_000)
        during = wait_until(self.incoming, timeout=5)
        connection.close()
        self.assertEqual([path.parent.name for path in during], ["incoming"])
        self.assertTrue(wait_until(lambda: not self.incoming(), timeout=5), self.incoming())
        self.assertEqual(self.state()["slideshow"]["photos"]["internal"], 0)

    def test_uploads_at_the_same_time(self) -> None:
        results: list[tuple[int, Any]] = []
        threads = [
            threading.Thread(target=lambda: results.append(self.upload("gleich.jpg")))
            for _ in range(3)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([status for status, _ in results], [200] * 3, results)
        self.assertEqual(len({answer["id"] for _, answer in results}), 3, results)
        self.assertEqual(self.state()["slideshow"]["photos"]["internal"], 3)
        self.assertEqual(self.incoming(), [])
        self.post("/api/v2/photos/delete", {"all": True})


class TimeLimitTest(UploadCase):
    """The time limit ends hanging clients but not the event stream."""

    def closed_by_peer(self, connection: socket.socket, timeout: float) -> bool:
        connection.settimeout(timeout)
        try:
            return connection.recv(100) == b""
        except socket.timeout:
            return False
        except ConnectionError:
            return True

    def stream_data(self, connection: socket.socket) -> bytes:
        connection.settimeout(3)
        data = b""
        try:
            while chunk := connection.recv(65536):
                data += chunk
        except socket.timeout:
            return data  # the stream stays open, three quiet seconds end the reading
        return data

    def test_time_limit(self) -> None:
        address, own = ("127.0.0.1", self.client.port), self.client.authority.encode()
        events = socket.create_connection(address)
        self.addCleanup(events.close)
        identity = self.client.identity_line()
        events.sendall(
            b"GET /api/v2/events HTTP/1.1\r\nHost: " + own + b"\r\n" + identity + b"\r\n"
        )
        hanging = socket.create_connection(address)
        self.addCleanup(hanging.close)
        hanging.sendall(b"GET /api/v2/state HTTP/1.1\r\nHost: loc")  # never completed
        upload = self.begin_upload("h.jpg", announced=4_000_000, sent=100_000)
        started = time.monotonic()
        self.assertEqual(len(wait_until(self.incoming, timeout=5)), 1)
        self.assertTrue(self.closed_by_peer(hanging, 50), "the hanging request stays open")
        seconds = time.monotonic() - started
        self.assertTrue(HEAD_S - 2 < seconds < HEAD_S + 8, f"head closed after {seconds:.0f} s")
        self.assertTrue(self.closed_by_peer(upload, 30), "the hanging upload stays open")
        seconds = time.monotonic() - started
        self.assertTrue(24 < seconds < 40, f"upload closed after {seconds:.0f} s, not about 30")
        self.assertTrue(wait_until(lambda: not self.incoming(), timeout=5), self.incoming())
        time.sleep(max(0.0, QUIET_S - (time.monotonic() - started)))
        data = self.stream_data(events)
        self.assertIn(b"text/event-stream", data)
        written = data.count(b": ready") + data.count(b"event: state")
        self.assertGreaterEqual(written, 2, data)  # a sign of life or an event every 25 s
        events.sendall(b"x")  # raises if the service had closed the stream
