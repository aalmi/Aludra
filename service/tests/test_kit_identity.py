"""The identity of requests: one honest name, used by the kit and by the service alike."""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar
from unittest import mock

from frame_kit import identity
from frame_kit import net as kit_net

from service.frame_service import net as service_net
from service.frame_service.photos.places import Pace, PlaceNames
from service.frame_service.write_window import WriteWindow
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

# Where requests are written: the service with its kit, and the plugins.
CODE = ("service/frame_service", "plugins")
BROWSER_NAME = "Mozilla/"


class _Handler(BaseHTTPRequestHandler):
    seen_agents: ClassVar[list[str]] = []

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Keep the test output free of access logs."""

    def do_GET(self) -> None:
        """Note who asks and answer like a source of place names."""
        self.seen_agents.append(self.headers.get("User-Agent", ""))
        body = b'{"address": {"city": "Musterstadt", "country_code": "de"}}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class IdentityTest(unittest.TestCase):
    """What `user_agent` says."""

    def test_project_version_and_the_address_of_the_project(self) -> None:
        placeholder = identity.PROJECT_URL.endswith(".invalid")
        address = "" if placeholder else f" (+{identity.PROJECT_URL})"
        self.assertEqual(identity.user_agent(), f"Aludra/2026.11.0{address}")

    def test_a_placeholder_is_not_sent_to_the_sources(self) -> None:
        # Until the project has an address, no request carries one that nobody can open.
        with mock.patch.object(
            identity, "PROJECT_URL", "https://PLACEHOLDER-PROJECT-ADDRESS.invalid"
        ):
            self.assertEqual(identity.user_agent(), "Aludra/2026.11.0")
            self.assertNotIn("PLACEHOLDER", identity.user_agent())

    def test_the_address_is_one_or_an_honest_placeholder(self) -> None:
        # Published: the repository. Before: a name that cannot be a real host (RFC 2606).
        self.assertRegex(
            identity.PROJECT_URL,
            r"^https://([a-z0-9.-]+/[A-Za-z0-9._/-]+|PLACEHOLDER-PROJECT-ADDRESS\.invalid)$",
        )

    def test_the_website_links_to_the_same_address(self) -> None:
        site = json.loads((REPO / "website/src/site.json").read_text(encoding="utf-8"))
        self.assertNotIn("github", site, "the website takes the address from the identity")
        page = (REPO / "website/en/index.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{identity.PROJECT_URL}"', page)

    def test_address_of_the_project_follows_in_brackets(self) -> None:
        with mock.patch.object(identity, "PROJECT_URL", "https://example.org/frame"):
            self.assertEqual(identity.user_agent(), "Aludra/2026.11.0 (+https://example.org/frame)")

    def test_version_follows_year_month_number(self) -> None:
        self.assertRegex(identity.VERSION, r"^20[0-9]{2}\.(1[0-2]|[1-9])\.(0|[1-9][0-9]*)$")
        self.assertRegex(identity.PROJECT, r"^[A-Za-z]+$")

    def test_identity_is_one_line_of_plain_characters(self) -> None:
        self.assertRegex(identity.user_agent(), r"^[\x21-\x7e]+( [\x21-\x7e]+)*$")


class EveryRequestCarriesIt(unittest.TestCase):
    """Kit, service and place names ask a server on this machine."""

    def setUp(self) -> None:
        server = HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
        _Handler.seen_agents.clear()

    def test_kit_service_and_place_names(self) -> None:
        folder = temp_dir(self)
        window = WriteWindow(active=False)
        stores = (folder / "place-names.json", folder / "place-requests.json")
        places = PlaceNames(*stores, window, self.base, Pace(), lambda: ("de", "de"))
        with mock.patch.object(identity, "PROJECT_URL", "https://example.org/frame"):
            kit_net.get_json(self.base)
            service_net.get_json(self.base)
            self.assertEqual(places._ask(52.52, 13.4), "Musterstadt")
        expected = "Aludra/2026.11.0 (+https://example.org/frame)"
        self.assertEqual(_Handler.seen_agents, [expected] * 3)


class NoBrowserName(unittest.TestCase):
    """Nothing that sends requests poses as a browser any more."""

    def test_no_file_of_service_and_plugins_names_a_browser(self) -> None:
        found = []
        checked = 0
        for folder in CODE:
            for path in sorted((REPO / folder).rglob("*")):
                inside = path.relative_to(REPO).parts
                if not path.is_file() or "tests" in inside or "__pycache__" in inside:
                    continue
                checked += 1
                if BROWSER_NAME.encode() in path.read_bytes():
                    found.append("/".join(inside))
        self.assertEqual(found, [])
        self.assertGreater(checked, 100, "the folders were not found")


if __name__ == "__main__":
    unittest.main()
