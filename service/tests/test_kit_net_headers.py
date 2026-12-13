"""Request headers of a data part and packed answers, against a server on this machine.

What a data part may add to a request, what the kit refuses before anything is sent, and
that a packed answer is unpacked within the size limit, also one built to burst it.
"""

from __future__ import annotations

import gzip
import hashlib
import threading
import tracemalloc
import unittest
from collections.abc import Collection, Mapping
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar

from frame_kit import identity, net

from tests.lib import plugin_testing

TEXT = b"a" * 1000
PACKED_TEXT = gzip.compress(TEXT)
# Bytes that packing cannot make smaller.
NOISE = b"".join(hashlib.sha512(bytes([number])).digest() for number in range(20))
BOMB_BYTES = 20_000_000
BOMB = gzip.compress(bytes(BOMB_BYTES))
MARK = '"v7"'
# path: (encoding the answer claims, body as sent)
PACKED = {
    "/packed": ("gzip", PACKED_TEXT),
    "/packed-json": ("GZIP", gzip.compress(b'{"c": 1.5}')),
    "/packed-noise": ("gzip", gzip.compress(NOISE)),
    "/bomb": ("gzip", BOMB),
    "/broken": ("gzip", b"this was never packed"),
    "/cut": ("gzip", PACKED_TEXT[:-12]),
    "/other-packing": ("br", TEXT),
    "/unpacked": ("identity", TEXT),
}


class _Handler(BaseHTTPRequestHandler):
    seen: ClassVar[list[dict[str, str]]] = []
    other_port: ClassVar[int] = 0  # of a second server on the same host

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Keep the test output free of access logs."""

    def do_GET(self) -> None:
        """Note the request headers and answer packed, plain, redirected or "not changed"."""
        self.seen.append({name.lower(): value for name, value in self.headers.items()})
        host = self.headers.get("Host", "")
        encoding, body = PACKED.get(self.path, ("", b"plain"))
        status = 200
        if self.path == "/marked" and self.headers.get("If-None-Match") == MARK:
            status, body = 304, b""
        if self.path.startswith("/redirect/"):
            status, body = 302, b""
        self.send_response(status)
        if self.path == "/redirect/same":
            self.send_header("Location", f"http://{host}/plain")
        if self.path == "/redirect/port":
            self.send_header("Location", f"http://127.0.0.1:{self.other_port}/plain")
        if self.path == "/redirect/other":
            self.send_header("Location", f"http://{host.replace('127.0.0.1', 'localhost')}/plain")
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ServerCase(unittest.TestCase):
    """Base: a server on this machine at `self.base` that notes the headers of every request."""

    def setUp(self) -> None:
        server = HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
        other = HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=other.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        _Handler.other_port = other.server_address[1]
        _Handler.seen.clear()

    def failure(self, path: str, **options: Any) -> net.FetchError:
        with self.assertRaises(net.FetchError) as raised:
            net.get_bytes(self.base + path, **options)
        error = raised.exception
        # Nothing that knows the address may hang on the error: it ends up in the journal.
        self.assertIsNone(error.__cause__)
        self.assertTrue(error.__context__ is None or error.__suppress_context__)
        return error


class OwnHeaders(ServerCase):
    """`headers` of `get_bytes` and `get_json`."""

    def test_headers_arrive_next_to_those_of_the_kit(self) -> None:
        own = {"Accept": "application/json", "Authorization": "Bearer testkey", "X-Probe": ""}
        self.assertEqual(net.get_bytes(self.base + "/plain", headers=own), b"plain")
        seen = _Handler.seen[0]
        self.assertEqual(seen["accept"], "application/json")
        self.assertEqual(seen["authorization"], "Bearer testkey")
        self.assertEqual(seen["x-probe"], "")
        self.assertEqual(seen["user-agent"], identity.user_agent())
        self.assertEqual(seen["accept-encoding"], "gzip")

    def test_without_headers_only_those_of_the_kit_are_sent(self) -> None:
        net.get_bytes(self.base + "/plain")
        net.get_bytes(self.base + "/plain", headers={})
        usual = {"host", "user-agent", "accept-encoding", "connection"}
        self.assertEqual([set(seen) for seen in _Handler.seen], [usual, usual])
        self.assertEqual(_Handler.seen[0]["user-agent"], identity.user_agent())

    def test_get_json_passes_them_on(self) -> None:
        answer = net.get_json(self.base + "/packed-json", headers={"X-Api-Version": "2"})
        self.assertEqual(answer, {"c": 1.5})
        self.assertEqual(_Handler.seen[0]["x-api-version"], "2")

    def test_not_changed_arrives_as_status_304(self) -> None:
        self.assertEqual(net.get_bytes(self.base + "/marked"), b"plain")
        error = self.failure("/marked", headers={"If-None-Match": MARK})
        self.assertEqual((error.status, error.offline), (304, False))

    def test_limits_of_number_and_length(self) -> None:
        most = {f"X-Number-{number}": "v" for number in range(net.MAX_HEADERS)}
        longest = {"X" * 40: "v" * 200}
        self.assertEqual(net.get_bytes(self.base + "/plain", headers=most), b"plain")
        self.assertEqual(net.get_bytes(self.base + "/plain", headers=longest), b"plain")
        self.assertEqual(_Handler.seen[1]["x" * 40], "v" * 200)
        del _Handler.seen[:]
        self.failure("/plain", headers={**most, "X-One-More": "v"})
        self.failure("/plain", headers={"X" * 41: "v"})
        self.failure("/plain", headers={"X-Long": "v" * 201})
        self.assertEqual(_Handler.seen, [], "nothing was sent")

    def test_headers_the_kit_keeps_to_itself(self) -> None:
        refused = ["User-Agent", "user-agent", "HOST", "Accept-Encoding", "Connection"]
        refused += ["Content-Length", "Transfer-Encoding", "Cookie", "Proxy-Authorization"]
        refused += ["proxy-anything"]
        for name in refused:
            with self.subTest(name=name):
                error = self.failure("/plain", headers={"Accept": "*/*", name: "testkey"})
                self.assertIn(name, str(error))
                self.assertNotIn("testkey", str(error))
                self.assertEqual((error.status, error.offline), (None, False))
        self.assertEqual(_Handler.seen, [], "nothing was sent")

    def test_malformed_headers(self) -> None:
        malformed: list[Any] = [
            {"": "v"},
            {"X Probe": "v"},
            {"X-Probe:": "v"},
            {"X-Pröbe": "v"},
            {"X-Probe\r\nHost": "v"},
            {"X-Probe": "v\r\nHost: example.org"},
            {"X-Probe": "tab\there"},
            {"X-Probe": "größer"},
            {"X-Probe": 5},
            {5: "v"},
            {"X-Probe": None},
            ["X-Probe"],
            "X-Probe: v",
        ]
        for headers in malformed:
            with self.subTest(headers=headers):
                error = self.failure("/plain", headers=headers)
                self.assertEqual((error.status, error.offline), (None, False))
        self.assertEqual(_Handler.seen, [], "nothing was sent")

    def test_redirect_to_another_host_does_not_get_them(self) -> None:
        own = {"Authorization": "Bearer testkey", "If-None-Match": MARK}
        net.get_bytes(self.base + "/redirect/same", headers=own)
        net.get_bytes(self.base + "/redirect/other", headers=own, redirect_hosts=["localhost"])
        asked, same_host, asked_again, other_host = _Handler.seen
        for seen in (asked, same_host, asked_again):
            self.assertEqual(seen.get("authorization"), "Bearer testkey")
            self.assertEqual(seen.get("if-none-match"), MARK)
        self.assertNotIn("authorization", other_host)
        self.assertNotIn("if-none-match", other_host)
        self.assertEqual(other_host["user-agent"], identity.user_agent())

    def test_redirect_to_another_port_of_the_same_host_does_not_get_them(self) -> None:
        own = {"Authorization": "Bearer testkey", "X-Probe": "mine"}
        self.assertEqual(net.get_bytes(self.base + "/redirect/port", headers=own), b"plain")
        asked, other_port = _Handler.seen
        self.assertEqual(asked.get("authorization"), "Bearer testkey")
        self.assertEqual(other_port["host"], f"127.0.0.1:{_Handler.other_port}")
        self.assertNotIn("authorization", other_port)
        self.assertNotIn("x-probe", other_port)


class PackedAnswers(ServerCase):
    """Answers with `Content-Encoding: gzip`."""

    def test_packed_answer_is_unpacked_and_a_plain_one_left_alone(self) -> None:
        self.assertLess(len(PACKED_TEXT), 100)
        self.assertEqual(net.get_bytes(self.base + "/packed"), TEXT)
        self.assertEqual(net.get_json(self.base + "/packed-json"), {"c": 1.5})
        self.assertEqual(net.get_bytes(self.base + "/unpacked"), TEXT)
        self.assertEqual(net.get_bytes(self.base + "/plain"), b"plain")
        self.assertEqual({seen["accept-encoding"] for seen in _Handler.seen}, {"gzip"})

    def test_limit_holds_for_the_unpacked_bytes(self) -> None:
        self.assertEqual(net.get_bytes(self.base + "/packed", limit_bytes=len(TEXT)), TEXT)
        error = self.failure("/packed", limit_bytes=len(TEXT) - 1)
        self.assertEqual((error.status, error.offline), (None, False))

    def test_limit_holds_for_the_transferred_bytes(self) -> None:
        transferred = len(PACKED["/packed-noise"][1])
        self.assertGreater(transferred, len(NOISE))
        self.assertEqual(net.get_bytes(self.base + "/packed-noise", limit_bytes=transferred), NOISE)
        self.failure("/packed-noise", limit_bytes=transferred - 1)

    def test_bomb_is_refused_without_being_unpacked(self) -> None:
        limit = 100_000
        self.assertLess(len(BOMB), limit, "the bomb passes the limit of the transfer")
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        error = self.failure("/bomb", limit_bytes=limit)
        peak = tracemalloc.get_traced_memory()[1]
        self.assertEqual((error.status, error.offline), (None, False))
        self.assertLess(peak, 20 * limit, "more was unpacked than the limit allows")
        self.assertLess(peak, BOMB_BYTES // 10)

    def test_broken_or_unknown_packing_is_a_fetch_error(self) -> None:
        for path in ("/broken", "/cut", "/other-packing"):
            with self.subTest(path=path):
                error = self.failure(path)
                self.assertEqual((error.status, error.offline), (None, False))
                self.assertEqual(str(error), "the answer of the source is unusable")


class StandInsOfPluginTests(unittest.TestCase):
    """`tests/lib/plugin_testing.py` hands the headers of a data part to the test."""

    def test_fake_network_notes_the_headers_of_every_request(self) -> None:
        network = plugin_testing.FakeNetwork()
        network.answers["https://api.example.org/"] = b"{}"
        with plugin_testing.network_replaced(network.download):
            net.get_json("https://api.example.org/a", headers={"If-None-Match": MARK})
            net.get_json("https://api.example.org/b")
        self.assertEqual(
            network.requests, ["https://api.example.org/a", "https://api.example.org/b"]
        )
        self.assertEqual(network.headers, [{"If-None-Match": MARK}, {}])
        network.forget_requests()
        self.assertEqual((network.requests, network.headers), ([], []))

    def test_refused_header_never_reaches_the_stand_in(self) -> None:
        network = plugin_testing.FakeNetwork()
        with plugin_testing.network_replaced(network.download), self.assertRaises(net.FetchError):
            net.get_bytes("https://api.example.org/a", headers={"Cookie": "a=b"})
        self.assertEqual(network.requests, [])

    def test_stand_in_with_five_parameters_gets_the_headers(self) -> None:
        seen: list[Mapping[str, str]] = []

        def download(
            url: str,
            limit_bytes: int,
            timeout_s: float,
            redirect_hosts: Collection[str],
            headers: Mapping[str, str],
        ) -> bytes:
            del url, limit_bytes, timeout_s, redirect_hosts
            seen.append(headers)
            return b"{}"

        with plugin_testing.network_replaced(download):
            net.get_json("https://api.example.org/a", headers={"Accept": "text/plain"})
        self.assertEqual(seen, [{"Accept": "text/plain"}])

    def test_stand_in_from_before_the_headers_still_answers(self) -> None:
        def download(
            url: str, limit_bytes: int, timeout_s: float = 15, redirect_hosts: Collection[str] = ()
        ) -> bytes:
            del url, limit_bytes, timeout_s, redirect_hosts
            return b'{"old": true}'

        with plugin_testing.network_replaced(download):
            answer = net.get_json("https://api.example.org/a", headers={"Accept": "text/plain"})
        self.assertEqual(answer, {"old": True})


if __name__ == "__main__":
    unittest.main()
