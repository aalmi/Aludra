"""The list of routes in docs/architecture.md (section "API") against the routes of the service.

The overview has to name every route the service answers and none it does not.
"""

from __future__ import annotations

import re
import unittest

from service.frame_service.api_v2 import routes as api_routes
from service.frame_service.server import remote_page
from service.frame_service.server.http import Route
from tests.static.files import REPO

DOCUMENT = REPO / "docs/architecture.md"
NAMED = re.compile(r"`(GET|POST) (/[^`?]*)(?:\?[^`]*)?`")
# A value for each placeholder of the document that the patterns of the routes accept.
SAMPLES = {
    "<id>": "abcdef0123456789abcdef01",
    "<name>": "picture.png",
    "<version>": "0123456789ab",
    "<file>": "app.js",
    "<code>": "FR",
}


def named_routes(text: str) -> list[tuple[str, str]]:
    """Return method and sample path of every route the section "API" names."""
    section = text.split("\n## API\n", 1)[1].split("\n## ", 1)[0]
    found = []
    for method, named in NAMED.findall(section):
        path = named
        for placeholder, sample in SAMPLES.items():
            path = path.replace(placeholder, sample)
        found.append((method, path))
    return found


def answered(route: Route, method: str, path: str) -> bool:
    """Tell whether a route takes this request."""
    return route.method == method and route.pattern.fullmatch(path) is not None


class RouteOverviewTest(unittest.TestCase):
    """docs/architecture.md lists exactly the routes of the service."""

    def setUp(self) -> None:
        self.routes = [*remote_page.ROUTES, *api_routes.ROUTES]
        self.named = named_routes(DOCUMENT.read_text(encoding="utf-8"))

    def test_every_route_of_the_service_is_named(self) -> None:
        missing = [
            f"{route.method} {route.pattern.pattern}"
            for route in self.routes
            if not any(answered(route, method, path) for method, path in self.named)
        ]
        self.assertEqual(missing, [])

    def test_every_named_route_is_answered(self) -> None:
        unknown = [
            f"{method} {path}"
            for method, path in self.named
            if not any(answered(route, method, path) for route in self.routes)
        ]
        self.assertEqual(unknown, [])

    def test_a_missing_route_would_be_seen(self) -> None:
        text = "\n## API\n| `GET /api/v2/state` | state |\n## Plugins\n`GET /api/v2/about`\n"
        self.assertEqual(named_routes(text), [("GET", "/api/v2/state")])


if __name__ == "__main__":
    unittest.main()
