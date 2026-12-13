"""The network part of the kit for data parts, against a server on this machine.

Limits, redirects, refused addresses, and that no failure tells the address (it holds keys).
"""

from __future__ import annotations

import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from typing import Any, ClassVar
from unittest import mock

from frame_kit import hosts, identity, net

from service.tests.runner_support import RunnerCase

KEY = "testkey"
# A data part that fetches with the kit and tells what else it could import.
USING_THE_KIT = """
    from frame_kit import net

    def importable(name):
        try:
            __import__(name)
        except ImportError:
            return False
        return True

    def fetch(request):
        others = {name: importable(name) for name in ("frame_service", "kept", "plugins")}
        try:
            answer = net.get_json(request["url"])
        except net.FetchError as error:
            answer = [str(error), error.status, error.offline]
        return {"data": {"answer": answer, "others": others}}
"""


class _Handler(BaseHTTPRequestHandler):
    seen_agents: ClassVar[list[str]] = []

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Keep the test output free of access logs."""

    def do_GET(self) -> None:
        """Answer with a body, a redirect or an error, depending on the path."""
        self.seen_agents.append(self.headers.get("User-Agent", ""))
        host = self.headers.get("Host", "")
        path = self.path.split("?", maxsplit=1)[0]
        redirects = {
            "/redirect/same": f"http://{host}/json",
            "/redirect/other": f"http://{host.replace('127.0.0.1', 'localhost')}/json",
            "/redirect/file": "file:///etc/hostname",
        }
        bodies = {"/json": b'{"c": 1.5}', "/body": b"0123456789", "/html": b"<html></html>"}
        body = bodies.get(path, b"")
        self.send_response(302 if path in redirects else 200 if path in bodies else 403)
        if path in redirects:
            self.send_header("Location", redirects[path])
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ServerCase(unittest.TestCase):
    """Base: a server on this machine at `self.base`."""

    def setUp(self) -> None:
        super().setUp()
        server = HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
        _Handler.seen_agents.clear()


class NetTest(ServerCase):
    """`get_bytes` and `get_json` ask only what they may ask and take only what fits."""

    def failure(self, path: str, **options: Any) -> net.FetchError:
        with self.assertRaises(net.FetchError) as raised:
            net.get_bytes(f"{self.base}{path}?apikey={KEY}", **options)
        error = raised.exception
        self.assertNotIn(KEY, str(error) + repr(error))
        self.assertIsNone(error.__cause__, "the error of urllib knows the address")
        self.assertTrue(error.__suppress_context__)
        return error

    def test_answer_and_user_agent(self) -> None:
        self.assertEqual(net.get_bytes(self.base + "/body", limit_bytes=10), b"0123456789")
        self.assertEqual(net.get_json(self.base + "/json"), {"c": 1.5})
        self.assertEqual(_Handler.seen_agents, [identity.user_agent()] * 2)

    def test_error_of_the_server_keeps_its_status(self) -> None:
        error = self.failure("/missing")
        self.assertEqual((error.status, error.offline), (403, False))

    def test_answer_over_the_limit_is_refused(self) -> None:
        error = self.failure("/body", limit_bytes=9)
        self.assertEqual((error.status, error.offline), (None, False))
        self.assertTrue(error.too_large, "asking again brings the same")
        self.assertFalse(self.failure("/missing").too_large)

    def test_answer_that_is_no_json(self) -> None:
        with self.assertRaisesRegex(net.FetchError, "not JSON") as raised:
            net.get_json(f"{self.base}/html?apikey={KEY}")
        self.assertEqual((raised.exception.status, raised.exception.offline), (None, False))
        self.assertTrue(raised.exception.__suppress_context__)

    def test_nobody_listening_counts_as_offline(self) -> None:
        with self.assertRaises(net.FetchError) as raised:
            net.get_json(f"http://127.0.0.1:1/list?apikey={KEY}", timeout_s=2)
        self.assertEqual((raised.exception.status, raised.exception.offline), (None, True))
        self.assertNotIn(KEY, str(raised.exception))

    def test_redirect_within_the_host_or_to_a_named_host_is_followed(self) -> None:
        self.assertEqual(net.get_json(self.base + "/redirect/same"), {"c": 1.5})
        named = net.get_json(self.base + "/redirect/other", redirect_hosts=["localhost"])
        self.assertEqual(named, {"c": 1.5})

    def test_redirect_to_another_host_or_scheme_is_refused(self) -> None:
        refused = [
            self.failure("/redirect/other"),
            self.failure("/redirect/other", redirect_hosts=["example.org"]),
        ]
        self.failure("/redirect/file")  # urllib itself refuses it, before the kit is asked
        self.assertEqual(len(_Handler.seen_agents), 3, "the target was never asked")
        for error in refused:
            self.assertEqual((error.denied, error.offline), (True, False), "not worth asking again")
            self.assertTrue(error.redirected, "told apart from an address the service refuses")
        self.assertFalse(self.failure("/missing").denied)
        self.assertFalse(self.failure("/missing").redirected)

    def test_addresses_that_are_never_requested(self) -> None:
        refused = ["http://example.org/a", "file:///etc/hostname", "ftp://127.0.0.1/a", "", "x"]
        refused += [
            "http://127.0.0.1.example.org/a",
            "http://[::1",
            "http://127.0.0.1@example.org/",
        ]
        with mock.patch.object(urllib.request, "build_opener") as build_opener:
            for address in refused:
                with self.subTest(address=address), self.assertRaises(net.FetchError):
                    net.get_bytes(address)
        build_opener.assert_not_called()

    def test_hosts_and_patterns(self) -> None:
        self.assertEqual(net.host_of("https://Images.Example.org:8443/a.jpg"), "images.example.org")
        self.assertEqual((net.host_of("https://[::1"), net.host_of("nothing")), ("", ""))
        self.assertTrue(net.host_matches("images.example.org", ["*.example.org"]))
        self.assertTrue(net.host_matches("example.org", ["example.org"]))
        self.assertFalse(net.host_matches("example.org", ["*.example.org", "example.com"]))
        self.assertFalse(net.host_matches("badexample.org", ["*.example.org"]))
        # The third form, read the same way as by the guard of the starter (frame_kit.hosts).
        self.assertTrue(net.host_matches("north-api.example.org", ["*-api.example.org"]))
        for other in ("-api.example.org", "a.north-api.example.org", "api.example.org"):
            self.assertFalse(net.host_matches(other, ["*-api.example.org"]), other)
        self.assertIs(net.host_matches, hosts.host_matches)

    def test_what_leads_to_this_machine(self) -> None:
        here = ("localhost", "127.0.0.1", "127.0.0.2", "127.255.255.254", "::1", "::1%lo0")
        for host in (*here, "::ffff:127.0.0.1", "0:0:0:0:0:0:0:1"):
            self.assertTrue(hosts.is_loopback(host), host)
        elsewhere = ("192.168.0.1", "10.0.0.1", "0.0.0.0", "::", "fe80::1", "example.org")  # noqa: S104
        for host in (*elsewhere, "localhost.example.org", "127.0.0.1.example.org", ""):
            self.assertFalse(hosts.is_loopback(host), host)
        self.assertIs(net.is_loopback, hosts.is_loopback)
        self.assertTrue(net.is_loopback_http("http://127.0.0.2:8080/a"))
        self.assertFalse(net.is_loopback_http("https://127.0.0.1/a"), "plain http only")
        self.assertEqual(
            {host for host in net.LOOPBACK_HOSTS if hosts.is_loopback(host)},
            set(net.LOOPBACK_HOSTS),
            "the names data parts may know agree with it",
        )


class FromADataPart(ServerCase, RunnerCase):
    """The starter offers the kit to a data part, and nothing else of the service."""

    def test_data_part_imports_the_kit_and_only_the_kit(self) -> None:
        outcome = self.run_plugin(USING_THE_KIT, {"url": self.base + "/json"})
        self.assertEqual(outcome.error, "")
        data = (outcome.result or {})["data"]
        self.assertEqual(data["answer"], {"c": 1.5})
        self.assertEqual(set(data["others"].values()), {False}, data["others"])

    def test_failure_reaches_the_data_part_as_a_fetch_error(self) -> None:
        outcome = self.run_plugin(USING_THE_KIT, {"url": self.base + "/missing"})
        answer = (outcome.result or {})["data"]["answer"]
        self.assertEqual(answer, ["the source answered with an error", 403, False])

    def test_host_missing_in_the_description_is_refused_and_reported(self) -> None:
        url = "https://undeclared.example.org/a"
        outcome = self.run_plugin(USING_THE_KIT, {"url": url}, network=("example.com",))
        answer = (outcome.result or {})["data"]["answer"]
        said = ["the service does not let this address through", None, False]
        self.assertEqual(answer, said, "told apart from a source that cannot be reached")
        self.assertEqual(outcome.denied, ["undeclared.example.org"])


class _Trickling(BaseHTTPRequestHandler):
    """Sends the head at once and then one byte of the body every 0.2 s."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Keep the test output free of access logs."""

    def do_GET(self) -> None:
        """Answer slowly. Stop when the asker has gone."""
        self.send_response(200)
        self.send_header("Content-Length", "100")
        self.end_headers()
        try:
            for _ in range(100):
                self.wfile.write(b"x")
                self.wfile.flush()
                time.sleep(0.2)
        except OSError:
            return  # the kit gave up, as it should


class TimeLimitTest(unittest.TestCase):
    """`timeout_s` holds for the whole answer, not for every wait between two bytes."""

    def test_an_answer_that_trickles_in_fails_in_time(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Trickling)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        started = time.monotonic()
        with self.assertRaises(net.FetchError) as raised:
            net.get_bytes(f"http://127.0.0.1:{server.server_address[1]}/", timeout_s=1)
        self.assertLess(time.monotonic() - started, 15, "not 20 s of trickling")
        self.assertEqual(str(raised.exception), "the source took longer than 1 s")
        self.assertFalse(raised.exception.offline)


class _Awkward(BaseHTTPRequestHandler):
    """A head that trickles in, a chain of slow redirects, a cut-off body, deep JSON."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Keep the test output free of access logs."""

    def do_GET(self) -> None:
        """Answer awkwardly, as the path says. Stop when the asker has gone."""
        try:
            getattr(self, "_" + self.path.strip("/").split("?")[0])()
        except OSError:
            return  # the kit gave up, as it should

    def _head(self) -> None:
        self.wfile.write(b"HTTP/1.1 200 OK\r\n")
        for _ in range(100):
            self.wfile.write(b"X-Slow: x\r\n")
            self.wfile.flush()
            time.sleep(0.2)

    def _hop(self) -> None:
        time.sleep(0.4)
        self.send_response(302)
        self.send_header("Location", f"http://{self.headers['Host']}/hop?{time.monotonic()}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _cut(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", "100")
        self.end_headers()
        self.wfile.write(b'{"a": 1}')
        self.close_connection = True

    def _deep(self) -> None:
        body = b"[" * 150_000
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class WholeRequestTest(unittest.TestCase):
    """The time limit holds for the head and redirects too. Broken answers are FetchErrors."""

    def setUp(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Awkward)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"

    def late(self, path: str) -> None:
        started = time.monotonic()
        with self.assertRaises(net.FetchError) as raised:
            net.get_bytes(self.base + path, timeout_s=1)
        self.assertLess(time.monotonic() - started, 15, path)
        self.assertEqual(str(raised.exception), "the source took longer than 1 s")

    def test_a_head_that_trickles_in_fails_in_time(self) -> None:
        self.late("/head")

    def test_a_chain_of_redirects_fails_in_time(self) -> None:
        self.late("/hop")

    def test_a_cut_off_answer_is_unusable(self) -> None:
        with self.assertRaises(net.FetchError) as raised:
            net.get_bytes(self.base + "/cut")
        self.assertEqual(str(raised.exception), "the answer of the source is unusable")

    def test_json_nested_too_deep_is_no_json(self) -> None:
        with self.assertRaises(net.FetchError) as raised:
            net.get_json(self.base + "/deep")
        self.assertEqual(str(raised.exception), "the answer of the source is not JSON")
