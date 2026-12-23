#!/usr/bin/env python3
"""Stands in for the service while the display is checked: serves /api/v2/ as the contract says.

The contract is docs/architecture.md. Who asks is not checked. Everything served is invented
(example data, drawn photos, place Berlin). A plugin's
views come from its own folder (tests/mock_views.py). Only the standard library is used.

    python3 -m display.tests.mock_service [--port 18042]      (from the project directory)

Besides the API there are eight addresses for tests:

    POST /mock/scenario   start again from the example state with these changes (see World.reset)
    POST /mock/down       {"down": true}: no answers from now on, {"down": false}: answers again
    GET  /mock/calls      the POST calls to /api/v2/ since the last scenario, and the questions
                          about one photo (`GET /api/v2/photos/<id>`, with body null)
    GET  /mock/reports    what the display reported with POST /api/v2/display since then
    GET  /mock/error      ?status=<n>: an error answer with that status and a sentence
    POST /mock/press      the power button of the device: `{}` short, `{"long": true}` held
    GET  /mock/plugin-views   the views of every plugin in `plugins/` (see mock_views.py)
    GET  /mock/moment-cases   the table of cases of the moment rows (tests/moment_cases.json)
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import re
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

from display.tests import mock_checks, mock_listing, mock_photos, mock_settings, mock_views
from display.tests.mock_base import BASE, NOW, REFERENCE_CAST
from display.tests.mock_events import EventLog
from display.tests.mock_wifi import networks as wifi_networks

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_PORT = 18042
MAX_BODY = 1_000_000
HOLD_LIMIT_S = 30  # how long a scenario with `hold_state` lets a question about the state hang
# What a POST to an address the scenario refuses gets.
REFUSED = mock_checks.error(HTTPStatus.SERVICE_UNAVAILABLE, "busy", "Das geht gerade nicht.")
PHOTO_DETAILS = re.compile(r"^/api/v2/photos/(\d{24})$")
PHOTO_IMAGE = re.compile(r"^/api/v2/photos/0{22}(\d\d)/image$")
PLUGIN_FILE = re.compile(r"^/api/v2/plugins/[a-z][a-z0-9_]+/files/photo-(\d\d)\.png$")
PLUGIN_POST = re.compile(r"^/api/v2/plugins/([a-z][a-z0-9_]+)$")
COUNTRY_EFFECT = re.compile(r"^/api/v2/countries/([^/]+)/effect$")
PLUGIN_GET = re.compile(r"^/api/v2/plugins/([a-z][a-z0-9_]+)/(describe|search)$")


class World:
    """The state the mock serves, and what was asked of it."""

    def __init__(self) -> None:
        """Start with the example state."""
        self.lock = threading.Lock()
        self.revision = 0
        self.sections: dict[str, Any] = {}
        self.plugins: list[dict[str, Any]] = []
        self.calls: list[dict[str, Any]] = []
        self.reports: list[dict[str, Any]] = []  # what the display says it shows, changes nothing
        self.down = False
        self.scenario: dict[str, Any] = {}
        self.refused: list[str] = []
        self.events_offered = True
        self.unreadable_images: dict[str, int] = {}
        self.countries_failures = 0
        self.events = EventLog()
        self.reset({})

    def reset(self, scenario: dict[str, Any]) -> None:
        """Start again from the example state, changed by `scenario`.

        Keys of a scenario, all optional: `state` (merged into the sections device, context,
        slideshow, layout and pairing), `plugins` (id -> changes to that plugin's entry: `data_file`
        names another example of the plugin's tests/data, an id outside the cast of the reference
        pictures adds that plugin from `plugins/` or tests/plugins), `only` (ids of the plugins to
        list, in this order), `down` (true: no answers), `refuse` (addresses whose POST fails with a
        sentence), `no_events` (true: no event stream), `networks` (what a scan finds), `scan_s`
        (how long a scan takes), `answer_s` (address of a POST -> seconds it answers late),
        `unreadable_images` and `slow_images` (photo id -> how many requests for its picture get 404
        first, seconds each one waits), `unlisted_photos` (positions in the list of photos that a
        page leaves out), `busy_searches` (how many searches of a plugin get 503 busy first),
        `diagnosis` (how a report ends), `countries` (fields of the answer to GET
        /api/v2/countries, `offered` also as codes), `countries_fail` (how many of those get 503
        first), `effect_fail` and `effect_s` (GET /api/v2/countries/<code>/effect, see
        mock_listing), `link`
        (mock_pairing) and `hold_state` (true: a question about the state hangs until the next
        scenario). plugin.json describes a shipped plugin.
        """
        with self.lock:
            self.revision += 1
            self.sections = copy.deepcopy(BASE)
            mock_settings.merge(self.sections, scenario.get("state", {}))
            changes = scenario.get("plugins", {})
            ids = scenario.get("only", list(REFERENCE_CAST))
            ids = ids + [plugin_id for plugin_id in changes if plugin_id not in ids]
            self.plugins = [
                mock_settings.plugin_entry(plugin_id, changes.get(plugin_id, {}), NOW)
                for plugin_id in ids
            ]
            self.calls, self.reports = [], []
            self.down = bool(scenario.get("down", False))
            self.scenario = scenario
            self.refused = list(scenario.get("refuse", []))
            self.events_offered = not scenario.get("no_events", False)
            self.unreadable_images = dict(scenario.get("unreadable_images", {}))
            self.countries_failures = int(scenario.get("countries_fail", 0))
        self.announce()

    def image_readable(self, number: str) -> bool:
        """Tell whether this request for photo `number` gets it (see `unreadable_images`)."""
        identifier = mock_photos.photo_id(int(number) - 1)
        with self.lock:
            left = int(self.unreadable_images.get(identifier, 0))
            self.unreadable_images[identifier] = left - 1
        return left <= 0

    def announce(self) -> None:
        """Tell the event streams that the state has a new revision."""
        self.events.publish("state", json.dumps({"revision": self.revision}))

    def state(self) -> dict[str, Any]:
        """Return the whole state as `GET /api/v2/state` delivers it."""
        with self.lock:
            state = {
                "api": 2,
                "revision": self.revision,
                "time": {"now": NOW, "zone": "Europe/Berlin", "offset_s": 7200},
                **copy.deepcopy(self.sections),
                "plugins": copy.deepcopy(self.plugins),
            }
            return mock_listing.completed(state, self.scenario)

    def photo_page(self, query: dict[str, list[str]]) -> dict[str, Any]:
        """Return one page of the list of photos as `GET /api/v2/photos` delivers it."""
        with self.lock:
            count = int(self.sections["slideshow"]["photos"]["count"])
            unlisted = self.scenario.get("unlisted_photos", [])
        offset, limit = int(query.get("offset", ["0"])[0]), int(query.get("limit", ["500"])[0])
        return mock_photos.page(count, offset, limit, unlisted)

    def photo(self, identifier: str) -> tuple[int, Any]:
        """Answer `GET /api/v2/photos/<id>` and note that it was asked."""
        with self.lock:
            self.calls.append({"path": f"/api/v2/photos/{identifier}", "body": None})
            count = int(self.sections["slideshow"]["photos"]["count"])
        found = mock_photos.details(identifier, count)
        return (200, found) if found else mock_settings.NOT_FOUND

    def report(self, path: str, body: dict[str, Any]) -> tuple[int, Any]:
        """Take `POST /api/v2/display`: noted for the tests, a failed part marked as by the service.

        A report about the photo also stands among the calls, in order with questions about a
        photo. Refused under the lock of `reset` (as in `act`): cleared or refused, never kept.
        """
        with self.lock:
            if path in self.refused:
                return REFUSED
            if (refusal := mock_checks.report(body, self.plugins)) is not None:
                return refusal
            self.reports.append(body)
            if "photo" in body:
                self.calls.append({"path": path, "body": body})
            self.revision += int(mock_settings.mark_failed(self.plugins, body.get("failed")))
        self.announce()
        return HTTPStatus.OK, {"ok": True}

    def press(self, long: bool) -> None:
        """Do what the service does on a press of the power button."""
        with self.lock:
            self.revision += 1
            mock_settings.press(self.sections["device"], long)
        self.announce()
        if long:
            self.events.publish("shutdown", "{}")

    def act(self, path: str, body: dict[str, Any]) -> tuple[int, Any] | None:
        """Carry out a POST to the API. Return status and answer, or None for the new state."""
        with self.lock:
            if path in self.refused:
                return REFUSED
            self.calls.append({"path": path, "body": body})
            self.revision += 1
            answer = None
            plugin = PLUGIN_POST.match(path)
            if path == "/api/v2/slideshow":
                self.sections["slideshow"]["pinned"] = body.get("pinned")
            elif plugin:
                context = self.sections["context"]
                answer = mock_listing.refusal(self.plugins, plugin.group(1), body, context)
                answer = answer or mock_settings.change_plugin(self.plugins, plugin.group(1), body)
            elif path != "/api/v2/settings":
                answer = mock_settings.act(path, body, self.sections, self.scenario)
            else:
                answer = mock_settings.apply_settings(self.sections, body, self.plugins, NOW)
        self.announce()
        time.sleep(float(self.scenario.get("answer_s", {}).get(path, 0)))
        return answer

    def countries(self) -> tuple[int, Any]:
        """Answer `GET /api/v2/countries`, the first ones failing as `countries_fail` says."""
        with self.lock:
            self.countries_failures -= 1
            if self.countries_failures >= 0:
                return mock_checks.error(503, "busy", "Gerade beschäftigt.")
            context = self.sections["context"]
            return mock_listing.country_lists(self.plugins, context, self.scenario)

    def answer(self, path: str, query: dict[str, list[str]]) -> tuple[int, Any] | None:
        """Answer a GET of the settings. None if the address is not one of them."""
        plugin, photo = PLUGIN_GET.match(path), PHOTO_DETAILS.match(path)
        text = query.get("q", [""])[0]
        if photo:
            return self.photo(photo.group(1))
        if effect := COUNTRY_EFFECT.match(path):
            context, code = self.sections["context"], effect.group(1)
            return mock_listing.country_effect(self.plugins, code, context, self.scenario)
        if plugin and plugin.group(2) == "describe":
            return mock_settings.describe(plugin.group(1))
        if plugin:
            return mock_settings.search(plugin.group(1), query, self.scenario)
        fixed: dict[str, Callable[[], tuple[int, Any]]] = {
            "/api/v2/places": lambda: mock_settings.places(text),
            "/api/v2/about": lambda: mock_settings.about(self.plugins),
            "/api/v2/time-zones": lambda: (200, {"zones": mock_settings.TIME_ZONES}),
            "/api/v2/countries": self.countries,
            "/api/v2/wifi/networks": lambda: wifi_networks(
                self.scenario, self.sections["device"]["wifi"]
            ),
        }
        return fixed[path]() if path in fixed else None


class Handler(BaseHTTPRequestHandler):
    """Answers one request from the world of the server."""

    world: World

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 (name from the base class)
        """Stay quiet: the tests read their own output."""

    def send_bytes(self, status: int, kind: str, body: bytes) -> None:
        """Send an answer with a body."""
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, value: Any, status: int = HTTPStatus.OK) -> None:
        """Send a JSON answer."""
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_bytes(status, "application/json; charset=utf-8", body)

    def send_error_json(self, status: int, code: str, message: str) -> None:
        """Send an error in the shape of the contract."""
        self.send_json({"error": {"code": code, "message": message}}, status)

    def refuse_while_down(self, path: str) -> bool:
        """Close the connection without an answer if the scenario says the service is gone."""
        if path.startswith("/api/") and self.world.down:
            self.close_connection = True
            return True
        return False

    def send_picture(self, number: str, size: str) -> None:
        """Send example photo `number` (counted from 1) as PNG, unless it is unreadable for now."""
        time.sleep(float(self.world.scenario.get("slow_images", {}).get(f"{int(number):024d}", 0)))
        if not self.world.image_readable(number):
            self.send_error_json(HTTPStatus.NOT_FOUND, "unreadable", "Das Foto ist nicht lesbar.")
            return
        self.send_bytes(HTTPStatus.OK, "image/png", mock_photos.picture(int(number) - 1, size))

    def do_GET(self) -> None:
        """Answer a GET request."""
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        image = PHOTO_IMAGE.match(url.path)
        file = PLUGIN_FILE.match(url.path)
        if self.refuse_while_down(url.path):
            return
        answer = self.world.answer(url.path, query)
        if answer is not None:
            self.send_json(answer[1], answer[0])
        elif url.path == "/api/v2/state":
            self.send_state(query.get("since", [""])[0])
        elif url.path == "/api/v2/photos":
            self.send_json(self.world.photo_page(query))
        elif image:
            self.send_picture(image.group(1), query.get("size", ["full"])[0])
        elif file:
            self.send_picture(file.group(1), "full")
        elif url.path == "/api/v2/events" and self.world.events_offered:
            self.send_events()
        elif not self.send_for_tests(url.path, query):
            self.send_error_json(HTTPStatus.NOT_FOUND, "not_found", "Das gibt es hier nicht.")

    def send_for_tests(self, path: str, query: dict[str, list[str]]) -> bool:
        """Answer a GET to one of the addresses for tests. False if it is none of them."""
        if path == "/mock/calls":
            self.send_json(self.world.calls)
        elif path == "/mock/reports":
            self.send_json(self.world.reports)
        elif path == "/mock/plugin-views":
            self.send_json(mock_views.all_views())
        elif path == "/mock/moment-cases":
            self.send_json(mock_views.moment_cases())
        elif path == "/mock/error":
            status = int(query.get("status", ["500"])[0])
            self.send_error_json(status, "unknown_plugin", f"Satz zu {status}.")
        else:
            return False
        return True

    def send_state(self, since: str) -> None:
        """Send the state, or 304 if the caller already has this revision."""
        given_up = time.monotonic() + HOLD_LIMIT_S
        while self.world.scenario.get("hold_state") and time.monotonic() < given_up:
            time.sleep(0.05)
        state = self.world.state()
        if since == str(state["revision"]):
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.end_headers()
        else:
            self.send_json(state)

    def send_events(self) -> None:
        """Serve the event stream until the caller hangs up or the scenario says stop."""
        self.close_connection = True
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        world = self.world
        world.events.stream(self.wfile, lambda: world.down or not world.events_offered)

    def do_POST(self) -> None:
        """Answer a POST request."""
        path = urlsplit(self.path).path
        if self.refuse_while_down(path):
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(min(length, MAX_BODY)) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            self.send_error_json(HTTPStatus.BAD_REQUEST, "bad_request", "Das war kein JSON-Objekt.")
        elif path == "/mock/scenario":
            self.world.reset(body)
            self.send_json({"revision": self.world.revision})
        elif path == "/mock/down":
            self.world.down = bool(body.get("down"))
            self.send_json({"down": self.world.down})
        elif path == "/api/v2/display":
            status, answer = self.world.report(path, body)
            self.send_json(answer, status)
        elif path == "/mock/press":
            self.world.press(body.get("long") is True)
            self.send_json({"ok": True})
        else:
            status, answer = self.world.act(path, body) or (HTTPStatus.OK, None)
            self.send_json(self.world.state() if answer is None else answer, status)


class Server(ThreadingHTTPServer):
    """The HTTP server. A caller that hangs up before the answer is complete is not an error."""

    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Report failures of the mock itself, but not callers that went away."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def main() -> None:
    """Serve until interrupted."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    options = parser.parse_args()
    Handler.world = World()
    Handler.protocol_version = "HTTP/1.1"
    server = Server(("127.0.0.1", options.port), Handler)
    print(f"mock service on http://127.0.0.1:{options.port}", flush=True)
    with server, contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()


if __name__ == "__main__":
    main()
