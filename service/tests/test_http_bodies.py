"""JSON bodies: a body that trickles in is ended in time, a public route takes only a small one.

A server of its own with two routes, so that the time limit can be shortened to a second.
"""

from __future__ import annotations

import socket
import threading
import time
import unittest
from typing import Any
from unittest import mock

from service.frame_service.pairing.callers import DEVICE, STRANGER, Caller
from service.frame_service.server import bodies
from service.frame_service.server.http import PUBLIC, Request, Server, route
from service.frame_service.server.slots import Slots

BODY_S = 1.0


def _echo(request: Request, body: dict[str, Any]) -> None:
    request.send_json({"got": len(str(body))})


class BodyCase(unittest.TestCase):
    """A server whose JSON bodies have to arrive within a second."""

    def setUp(self) -> None:
        patch = mock.patch.object(Request, "body_s", BODY_S)
        patch.start()
        self.addCleanup(patch.stop)
        self.app = app = mock.Mock()
        app.paths.limits.json_max_bytes = 200_000
        app.pairing.identify.return_value = Caller(DEVICE, "phone")
        self.release = threading.Event()
        self.addCleanup(self.release.set)
        routes = [
            route("GET", r"/slow", self.slow, access=PUBLIC),
            route("POST", r"/open", _echo, json=True, access=PUBLIC),
            route("POST", r"/paired", _echo, json=True),
        ]
        self.server = server = Server(("127.0.0.1", 0), app, routes)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.address = ("127.0.0.1", server.server_address[1])

    def slow(self, request: Request) -> None:
        """Answer only when the test lets go, like a peer that does not read what it asked for."""
        self.release.wait(10)
        request.send_json({})

    def send_head(self, path: str, length: int) -> socket.socket:
        connection = socket.create_connection(self.address)
        self.addCleanup(connection.close)
        head = (
            f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
            f"Content-Length: {length}\r\n\r\n"
        )
        connection.sendall(head.encode())
        return connection

    def answer(self, connection: socket.socket, timeout: float) -> bytes:
        """Return what the server sends until it closes or `timeout` passes."""
        connection.settimeout(timeout)
        data = b""
        try:
            while chunk := connection.recv(65536):
                data += chunk
        except socket.timeout:
            return data + b"<<still open>>"
        except ConnectionError:
            return data
        return data


class TrickleTest(BodyCase):
    """The body as a whole has a time limit, not only each read of it."""

    def trickle(self, connection: socket.socket, pieces: list[bytes], pause_s: float) -> None:
        def send() -> None:
            for piece in pieces:
                time.sleep(pause_s)
                try:
                    connection.sendall(piece)
                except OSError:
                    return  # closed by the server: what the test waits for

        threading.Thread(target=send, daemon=True).start()

    def test_a_body_that_trickles_in_is_ended(self) -> None:
        body = b'{"x": "' + b"A" * 90 + b'"}'
        connection = self.send_head("/paired", len(body))
        started = time.monotonic()
        self.trickle(connection, [bytes([byte]) for byte in body], 0.2)  # 20 s in all
        answer = self.answer(connection, 6)
        self.assertEqual(answer, b"", "closed without an answer")
        self.assertLess(time.monotonic() - started, BODY_S + 3)

    def test_a_body_in_pieces_within_the_limit_is_read(self) -> None:
        body = b'{"code": "123456"}'
        connection = self.send_head("/open", len(body))
        self.trickle(connection, [body[:5], body[5:12], body[12:]], 0.2)
        answer = self.answer(connection, 3)
        self.assertTrue(answer.startswith(b"HTTP/1.1 200"), answer[:200])


class StrangerTest(BodyCase):
    """A stranger who announces a body and never sends it holds no place of the server."""

    def waiting_for_body(self, caller: Caller) -> socket.socket:
        """Announce a body on the public route as `caller` and send none of it."""
        self.app.pairing.identify.return_value = caller
        connection = self.send_head("/open", 10)
        time.sleep(0.4)  # the head is read, longer than the limit for a waiting connection
        return connection

    def test_a_stranger_gets_only_a_few_seconds_for_the_body(self) -> None:
        patch = mock.patch.object(bodies, "STRANGER_BODY_S", 0.3)
        patch.start()
        self.addCleanup(patch.stop)
        started = time.monotonic()
        connection = self.waiting_for_body(Caller(STRANGER))
        self.assertEqual(self.answer(connection, 3), b"", "closed without an answer")
        self.assertLess(time.monotonic() - started, BODY_S, "before the limit of a paired one")

    def test_a_stranger_can_be_pushed_out_while_its_body_is_missing(self) -> None:
        self.server.slots = Slots(head_s=0.2, stranger_s=0.2)
        connection = self.waiting_for_body(Caller(STRANGER))
        self.assertEqual(self.answer(connection, 0.1), b"<<still open>>")
        self.server.slots.sweep_once()
        self.assertEqual(self.answer(connection, 0.3), b"", "it gave up its place")

    def test_a_paired_device_is_not_pushed_out_while_it_sends(self) -> None:
        self.server.slots = Slots(head_s=0.2)
        connection = self.waiting_for_body(Caller(DEVICE, "phone"))
        self.server.slots.sweep_once()
        self.assertEqual(self.answer(connection, 0.3), b"<<still open>>")

    def being_answered(self, caller: Caller) -> socket.socket:
        """Ask as `caller` for something public whose answer takes its time."""
        self.app.pairing.identify.return_value = caller
        self.server.slots = Slots(head_s=5, stranger_s=0.2)
        connection = socket.create_connection(self.address)
        self.addCleanup(connection.close)
        connection.sendall(b"GET /slow HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        time.sleep(0.4)
        self.server.slots.sweep_once()
        return connection

    def test_a_stranger_can_be_pushed_out_while_it_is_answered(self) -> None:
        connection = self.being_answered(Caller(STRANGER))
        self.assertEqual(self.answer(connection, 0.3), b"", "it gave up its place")

    def test_a_paired_device_is_not_pushed_out_while_it_is_answered(self) -> None:
        connection = self.being_answered(Caller(DEVICE, "phone"))
        self.assertEqual(self.answer(connection, 0.3), b"<<still open>>")

    def test_a_stranger_who_sends_the_body_is_answered(self) -> None:
        self.app.pairing.identify.return_value = Caller(STRANGER)
        connection = self.send_head("/open", 2)
        connection.sendall(b"{}")
        self.assertTrue(self.answer(connection, 0.5).startswith(b"HTTP/1.1 200"))
        connection.sendall(b"GET /nothing HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        self.assertTrue(self.answer(connection, 0.5).startswith(b"HTTP/1.1 404"), "still usable")


class PublicSizeTest(BodyCase):
    """Anyone in the network may post to a public route, but only a few bytes."""

    def post(self, path: str, size: int) -> bytes:
        body = b'{"x": "' + b"A" * (size - 9) + b'"}'
        connection = self.send_head(path, len(body))
        connection.sendall(body)
        return self.answer(connection, 3)[:40]

    def test_public_routes_take_small_bodies(self) -> None:
        small, large = bodies.PUBLIC_JSON_MAX_BYTES, bodies.PUBLIC_JSON_MAX_BYTES + 1
        self.assertTrue(self.post("/open", small).startswith(b"HTTP/1.1 200"))
        self.assertTrue(self.post("/open", large).startswith(b"HTTP/1.1 413"))
        self.assertTrue(self.post("/paired", 50_000).startswith(b"HTTP/1.1 200"))


if __name__ == "__main__":
    unittest.main()
