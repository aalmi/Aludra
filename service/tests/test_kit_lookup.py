"""Looking up a name counts towards the time limit of a request (`frame_kit/timed.py`).

`getaddrinfo` has no time limit of its own: a name server that does not answer kept a place
search of the core waiting far beyond its limit. The lookup is stood in for here. The source
is a server on this machine, asked under the name `localhost`.
"""

from __future__ import annotations

import http.server
import socket
import threading
import time
import unittest
from typing import Any
from unittest import mock

from frame_kit import net as kit_net
from frame_kit import timed

from service.frame_service import net as core_net

LOOKUP = socket.getaddrinfo


class Source(http.server.BaseHTTPRequestHandler):
    """Answers every path with a small JSON object."""

    def do_GET(self) -> None:
        """Answer."""
        body = b'{"reached": true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Write nothing."""


class LookupCase(unittest.TestCase):
    """A source on this machine, and a name service the test can make hang or fail."""

    def setUp(self) -> None:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Source)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.url = f"http://localhost:{server.server_address[1]}/target"
        self.hanging = threading.Event()  # set: lookups wait until `answering` is set
        self.answering = threading.Event()
        self.addCleanup(self.answering.set)  # no lookup outlives its test
        self.failure: OSError | None = None
        self.asked = 0
        patch = mock.patch("socket.getaddrinfo", self.look_up)
        patch.start()
        self.addCleanup(patch.stop)

    def look_up(self, host: Any, port: Any, *more: Any) -> Any:
        self.asked += 1
        if self.hanging.is_set():
            self.answering.wait(20)
        if self.failure:
            raise self.failure
        return LOOKUP("127.0.0.1" if host == "localhost" else host, port, *more)

    def seconds(self, fetch: Any, error: type[BaseException]) -> tuple[float, BaseException]:
        started = time.monotonic()
        with self.assertRaises(error) as raised:
            fetch()
        return time.monotonic() - started, raised.exception


class LookupTimeTest(LookupCase):
    """A name service that does not answer ends a request at its time limit, not later."""

    def test_the_source_is_reached_under_its_name(self) -> None:
        self.assertEqual(core_net.get_json(self.url), {"reached": True})
        self.assertEqual(kit_net.get_json(self.url), {"reached": True})
        self.assertGreaterEqual(self.asked, 2, "the name was looked up through the stand-in")

    def test_a_request_of_the_core_ends_at_its_limit(self) -> None:
        self.hanging.set()
        taken, _ = self.seconds(lambda: core_net.get_json(self.url, timeout_s=1), TimeoutError)
        self.assertLess(taken, 2.5, "not as long as the name service likes")

    def test_a_request_of_a_data_part_ends_at_its_limit(self) -> None:
        self.hanging.set()
        fetch = lambda: kit_net.get_bytes(self.url, timeout_s=1)  # noqa: E731 - one call
        taken, error = self.seconds(fetch, kit_net.FetchError)
        self.assertLess(taken, 2.5)
        self.assertEqual(str(error), "the source took longer than 1 s")

    def test_a_name_nobody_knows_fails_as_before(self) -> None:
        self.failure = socket.gaierror(socket.EAI_NONAME, "name or service not known")
        taken, _ = self.seconds(lambda: core_net.get_json(self.url), OSError)
        self.assertLess(taken, 1, "at once, not at the time limit")
        with self.assertRaises(kit_net.FetchError) as raised:
            kit_net.get_bytes(self.url)
        self.assertTrue(raised.exception.offline, "worth asking again soon")

    def test_hanging_lookups_do_not_pile_up(self) -> None:
        self.hanging.set()
        places = timed.LOOKUPS._value
        for _ in range(places + 2):
            taken, _ = self.seconds(
                lambda: core_net.get_json(self.url, timeout_s=0.3), TimeoutError
            )
            self.assertLess(taken, 1.5)
        self.assertEqual(self.asked, places, "the others waited for a place and started nothing")
        self.hanging.clear()
        self.answering.set()
        deadline = time.monotonic() + 5
        while timed.LOOKUPS._value < places and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(core_net.get_json(self.url), {"reached": True}, "places are free again")


if __name__ == "__main__":
    unittest.main()
