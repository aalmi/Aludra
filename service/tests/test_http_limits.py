"""Malformed, oversized and unknown requests get a clear answer and never hang the service."""

from __future__ import annotations

import http.client
import json
import socket
import unittest
from unittest import mock

from service.frame_service.server import heads
from service.frame_service.server.http import Server
from service.frame_service.server.slots import TOTAL
from service.tests.api_support import ApiCase
from tests.lib.client import JSON_HEADERS
from tests.lib.waiting import wait_until

HEAD = b"POST /api/v2/device HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\n"
NEXT_REQUEST = b"GET /api/v2/state HTTP/1.1\r\nHost: localhost\r\n\r\n"
TIMED_OUT = b"<<zeit>>"
ABORTED = b"<<abbruch>>"
HUGE_UPLOAD = (
    b"POST /api/v2/photos?name=a.jpg HTTP/1.1\r\nHost: localhost\r\n"
    b"Content-Type: application/octet-stream\r\nContent-Length: 99999999999\r\n\r\nAAAA"
)


class LengthTest(ApiCase):
    """The length of a body is checked before it is read, and a refusal closes the connection."""

    def assert_refused(self, request: bytes, code: bytes, responses: int = 1) -> bytes:
        answer = self.client.raw(request, 5)
        self.assertTrue(answer.startswith(b"HTTP/1.1 " + code), answer[:200])
        self.assertEqual(answer.count(b"HTTP/1.1 "), responses, answer[:400])
        self.assertNotIn(TIMED_OUT, answer)
        return answer

    def test_lengths_that_are_no_lengths(self) -> None:
        answer = self.assert_refused(HEAD + b"Content-Length: -5\r\n\r\n", b"400")
        self.assertIn(b"Connection: close", answer)
        self.assert_refused(HEAD + b"Content-Length: abc\r\n\r\n", b"400")
        # What `int` reads but no length looks like: a sign, a separator of digits.
        for length in (b"+2", b"2_0", b"0x2"):
            self.assert_refused(HEAD + b"Content-Length: " + length + b"\r\n\r\n{}", b"400")
        chunked = HEAD + b"Transfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n"
        self.assert_refused(chunked, b"411")

    def test_too_large_bodies_are_not_read_and_not_taken_for_a_request(self) -> None:
        big = b'{"x":"' + b"A" * 300000 + b'"}'
        request = HEAD + b"Content-Length: %d\r\n\r\n" % len(big) + big + NEXT_REQUEST
        self.assert_refused(request, b"413")
        self.assert_refused(HUGE_UPLOAD + NEXT_REQUEST, b"413")

    def test_the_body_of_a_get_is_not_taken_for_the_next_request(self) -> None:
        hidden = b"POST /api/v2/device HTTP/1.1\r\nHost: localhost\r\n\r\n"
        head = b"GET /api/v2/state HTTP/1.1\r\nHost: localhost\r\n"
        answer = self.client.raw(head + b"Content-Length: %d\r\n\r\n" % len(hidden) + hidden, 5)
        self.assertTrue(answer.startswith(b"HTTP/1.1 200"), answer[:200])
        self.assertEqual(answer.count(b"HTTP/1.1 "), 1, "one request, one answer")
        self.assertNotIn(TIMED_OUT, answer, "the connection is closed after it")
        self.assertNotIn(ABORTED, answer)

    def test_json_that_is_no_object_leaves_the_connection_usable(self) -> None:
        last = NEXT_REQUEST[:-2] + b"Connection: close\r\n\r\n"
        self.assert_refused(HEAD + b"Content-Length: 3\r\n\r\n[1]" + last, b"400", responses=2)

    def test_unknown_paths(self) -> None:
        request = (
            HEAD.replace(b"/api/v2/device", b"/api/v2/nothing") + b"Content-Length: 2\r\n\r\n{}"
        )
        self.assert_refused(request, b"404")
        status, answer, _ = self.get("/api/v2/nothing")
        self.assertEqual((status, answer["error"]["code"]), (404, "not_found"))
        self.assertEqual(answer["error"]["message"], "Das gibt es im Gerät nicht.")
        for path in ("/nothing", "/api/v2/photos/999999999999999999999/image", "/etc/passwd"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_a_stranger_does_not_learn_which_ways_there_are(self) -> None:
        stranger = self.client.stranger()
        status, answer, _ = stranger.get("/api/v2/nothing")
        self.assertEqual((status, answer["error"]["code"]), (401, "not_paired"))
        self.assertEqual(stranger.post("/api/v2/nothing", {})[0], 401)
        self.assertEqual(stranger.get("/nothing")[0], 404, "outside the API there is the page")

    def test_a_head_has_a_size_limit_as_a_whole(self) -> None:
        line = b"X-Filler: " + b"a" * 1000 + b"\r\n"
        start = b"GET /api/v2/state HTTP/1.1\r\nHost: localhost\r\n"
        usual = self.client.raw(start + line * 20 + b"Connection: close\r\n\r\n", 5)
        self.assertTrue(usual.startswith(b"HTTP/1.1 200"), usual[:100])
        limit = heads.MAX_HEAD_BYTES
        first_line = b"GET /" + b"a" * limit + b" HTTP/1.1\r\nHost: localhost\r\n\r\n"
        for request in (start + line * (limit // len(line) + 1) + b"\r\n", first_line):
            answer = self.assert_refused(request, b"431")
            self.assert_error_in_json(answer)

    def test_the_refusal_of_a_huge_head_arrives_whole(self) -> None:
        """What the peer has sent beyond the limit is taken in: it sees the answer, no abort."""
        line = b"X-Filler: " + b"a" * 1000 + b"\r\n"
        start = b"GET /api/v2/state HTTP/1.1\r\nHost: localhost\r\n"
        for _ in range(5):
            answer = self.assert_refused(start + line * 2000 + b"\r\n", b"431")
            self.assertNotIn(ABORTED, answer)
            self.assert_error_in_json(answer)

    def test_what_the_base_class_refuses_is_answered_like_the_api(self) -> None:
        for request, status in (
            (b"PUT /api/v2/state HTTP/1.1\r\nHost: localhost\r\n\r\n", b"501"),
            (b"GET /api/v2/state HTTP/7.5\r\nHost: localhost\r\n\r\n", b"505"),
            (b"GET /api/v2/state HTTP/1.1\r\nHost: localhost\r\n" + b"X: 1\r\n" * 101, b"431"),
        ):
            self.assert_error_in_json(self.assert_refused(request + b"\r\n", status))

    def assert_error_in_json(self, answer: bytes) -> None:
        head, _, body = answer.partition(b"\r\n\r\n")
        self.assertIn(b"Content-Type: application/json", head)
        self.assertIn(b"Connection: close", head)
        self.assertEqual(json.loads(body)["error"]["code"], "bad_request", answer[:300])

    def test_many_requests_on_one_connection(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.client.port, timeout=10)
        self.addCleanup(connection.close)
        statuses = []
        identity = self.client.identity()
        for _ in range(5):
            connection.request("GET", "/api/v2/state", headers=identity)
            response = connection.getresponse()
            response.read()
            statuses.append(response.status)
            headers = {**JSON_HEADERS, **identity}
            connection.request("POST", "/api/v2/device", b'{"action": "wake"}', headers)
            response = connection.getresponse()
            response.read()
            statuses.append(response.status)
        self.assertEqual(statuses, [200] * 10)


class ConnectionLimitTest(ApiCase):
    """More connections than the service answers at once are closed at once, not queued."""

    def open_idle(self) -> socket.socket:
        connection = socket.create_connection(("127.0.0.1", self.client.port))
        connection.sendall(b"GET /api/v2/state HTTP/1.1\r\n")  # never completed
        return connection

    def test_connections_beyond_the_limit(self) -> None:
        idle = [self.open_idle() for _ in range(TOTAL)]
        try:
            extra = self.open_idle()
            extra.settimeout(5)
            try:
                answer = extra.recv(100)
            except ConnectionResetError:
                answer = b""  # closed with what was sent still unread: the same for the asker
            self.assertEqual(answer, b"", "closed without an answer")
            extra.close()
        finally:
            for connection in idle:
                connection.close()
        status = wait_until(self.answers, timeout=10)
        self.assertTrue(status, "the freed places answer again")

    def answers(self) -> bool:
        """Whether a request gets its answer. A place not yet freed closes it without one."""
        try:
            return self.get("/api/v2/state")[0] == 200
        except ConnectionError:  # the service has not yet seen the idle connections go
            return False


class BindTest(unittest.TestCase):
    """Binding the port asks no resolver: at boot there may be none that answers."""

    def test_bind_without_name_lookup(self) -> None:
        with (
            mock.patch.object(socket, "getfqdn", return_value="localhost") as forward,
            mock.patch.object(socket, "gethostbyaddr") as reverse,
        ):
            server = Server(("127.0.0.1", 0), mock.Mock(), [])
            self.addCleanup(server.server_close)
        self.assertEqual(forward.call_count + reverse.call_count, 0)
        port = server.server_address[1]
        self.assertEqual((server.server_name, server.server_port), ("127.0.0.1", port))
