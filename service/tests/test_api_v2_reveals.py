"""A plugin that makes a secret visible, in a running service: its data stay on the device.

The rules are in docs/plugins.md (`reveals`). The requests "from another device"
come from a paired browser and really from another address than
127.0.0.1: from a second loopback address where the system has one (Linux), otherwise over the
address of this machine in its network (macOS). Without either the test is skipped. The same
rules are tested without a network in test_declarations.py.
"""

from __future__ import annotations

import http.client
import json
import socket
from pathlib import Path
from typing import Any, ClassVar

from service.tests.plugin_support import write_plugin
from tests.lib.checks import CheckCase
from tests.lib.client import Client
from tests.lib.stack import ServiceStack
from tests.lib.waiting import wait_until

PASSWORD = "geheim-fuer-gaeste"  # noqa: S105 - invented, the secret this test follows
SECOND_LOOPBACK = "127.0.0.2"
# A data part that shows its secret, as a QR code of the guest network would, in data and a file.
SHOWING = """
    import pathlib

    def fetch(request):
        password = request["settings"]["password"]
        if not password:
            return {"setup": "Enter the password."}
        pathlib.Path(request["files_dir"], "code.txt").write_text(password, encoding="utf-8")
        link = {"title": password, "source": "Gast", "url": "https://wlan.example/" + password}
        return {"data": {"code": password, "picture": "file:code.txt"}, "links": [link]}
"""
SETTINGS = [{"key": "password", "type": "secret"}, {"key": "note", "type": "secret"}]


def _network_address() -> str | None:
    """Return the address of this machine in its network, None without one (nothing is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # TEST-NET-1: only chooses the route
        except OSError:
            return None
        address = str(probe.getsockname()[0])
    return None if address.startswith("127.") else address


def _reaches(port: int, target: str, source: str | None) -> bool:
    try:
        with socket.create_connection(
            (target, port), 2, source_address=(source, 0) if source else None
        ):
            return True
    except OSError:
        return False


class Elsewhere:
    """Sends requests of a paired browser that reach the service from another address."""

    def __init__(self, display: Client) -> None:
        """Find a way to come from elsewhere. `usable` says whether there is one.

        `display`: the client of the display, which pairs the browser with the code it shows.
        """
        self.port = port = display.port
        self.target = "127.0.0.1"
        self.source: str | None = SECOND_LOOPBACK
        self.usable = _reaches(port, self.target, self.source)
        network = None if self.usable else _network_address()
        if network is not None:
            self.target, self.source = network, None
            self.usable = _reaches(port, network, None)
        self.identity = {"Cookie": display.paired().cookie} if self.usable else {}

    def request(
        self, method: str, path: str, payload: Any = None, identity: dict[str, str] | None = None
    ) -> tuple[int, Any]:
        """Send one request. Return the status and the parsed answer (None if not JSON).

        `identity`: headers that say who asks, instead of the cookie of the paired browser.
        """
        source = (self.source, 0) if self.source else None
        connection = http.client.HTTPConnection(self.target, self.port, 30, source_address=source)
        body = None if payload is None else json.dumps(payload).encode()
        headers = {
            "Host": f"{self.target}:{self.port}",
            **(self.identity if identity is None else identity),
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        try:
            return response.status, json.loads(data)
        except ValueError:
            return response.status, None


class SecretMadeVisible(CheckCase):
    """Only the display on the device gets what a plugin with `reveals` shows."""

    stack: ClassVar[ServiceStack]
    elsewhere: ClassVar[Elsewhere]

    @classmethod
    def setUpClass(cls) -> None:
        """Start the service with the plugin `reveal` among the plugins of the user."""

        def add_plugin(data_dir: Path) -> None:
            described: dict[str, Any] = {"settings": SETTINGS, "reveals": ["password"]}
            write_plugin(data_dir / "data/plugins", "reveal", SHOWING, **described)

        cls.stack = ServiceStack(wait_for_sources=False, prepare=add_plugin)
        cls.addClassCleanup(cls.stack.close)
        cls.elsewhere = Elsewhere(cls.stack.client)
        cls.post("/api/v2/plugins/reveal", {"enabled": True, "settings": {"password": PASSWORD}})
        if not wait_until(lambda: cls.reveal_here()["status"] == "ok", timeout=30):
            raise AssertionError(
                f"the plugin did not fetch: {cls.reveal_here()}\n{cls.stack.log()}"
            )

    @classmethod
    def post(cls, path: str, payload: Any) -> tuple[int, Any]:
        origin = {"Origin": f"http://{cls.stack.client.authority}"}
        return cls.stack.client.post(path, payload, origin)

    @classmethod
    def reveal_here(cls) -> dict[str, Any]:
        """Return the plugin as the display on the device gets it."""
        state = cls.stack.client.get("/api/v2/state")[1]
        found: dict[str, Any] = next(entry for entry in state["plugins"] if entry["id"] == "reveal")
        return found

    def reveal_elsewhere(self) -> dict[str, Any]:
        """Return the plugin as another device gets it. Skips without a way to be one."""
        if not self.elsewhere.usable:
            self.skipTest("this machine offers no second address to ask the service from")
        status, state = self.elsewhere.request("GET", "/api/v2/state")
        self.assertEqual(status, 200)
        found: dict[str, Any] = next(entry for entry in state["plugins"] if entry["id"] == "reveal")
        return found

    def test_the_display_on_the_device_gets_data_and_file(self) -> None:
        here = self.reveal_here()
        self.assertEqual((here["local_only"], here["origin"]), (True, "user"))
        self.assertEqual(here["data"], {"code": PASSWORD, "picture": "file:code.txt"})
        self.assertEqual([link["title"] for link in here["links"]], [PASSWORD])
        self.assertIs(here["settings"]["password"], True, "the setting itself stays a secret")
        status, _, body = self.stack.client.request("GET", "/api/v2/plugins/reveal/files/code.txt")
        self.assertEqual((status, body.decode()), (200, PASSWORD))

    def test_another_device_gets_the_plugin_without_its_data(self) -> None:
        away, here = self.reveal_elsewhere(), self.reveal_here()
        self.assertEqual((away["local_only"], away["data"], away["status"]), (True, None, "ok"))
        self.assertIsNone(away["links"], "nor its links")
        self.assertEqual({**away, "data": here["data"], "links": here["links"]}, here)
        _, state = self.elsewhere.request("GET", "/api/v2/state")
        self.assertNotIn(PASSWORD, json.dumps(state))

    def test_another_device_gets_no_file_of_the_plugin(self) -> None:
        self.reveal_elsewhere()
        for name in ("code.txt", "missing.txt"):
            status, answer = self.elsewhere.request("GET", f"/api/v2/plugins/reveal/files/{name}")
            self.assertEqual((status, answer["error"]["code"]), (403, "local_only"), name)

    def test_the_token_of_the_display_does_not_count_from_elsewhere(self) -> None:
        self.reveal_elsewhere()
        display = self.stack.client.identity()
        status, answer = self.elsewhere.request("GET", "/api/v2/state", identity=display)
        self.assertEqual((status, answer["error"]["code"]), (401, "not_paired"))

    def test_another_device_cannot_report_for_the_display(self) -> None:
        self.reveal_elsewhere()
        status, answer = self.elsewhere.request("POST", "/api/v2/display", {"detail": "reveal"})
        self.assertEqual((status, answer["error"]["code"]), (403, "local_only"))

    def test_the_description_marks_the_setting_for_every_surface(self) -> None:
        self.reveal_elsewhere()
        here = self.stack.client.get("/api/v2/plugins/reveal/describe")[1]
        away = self.elsewhere.request("GET", "/api/v2/plugins/reveal/describe")[1]
        reveals = {setting["key"]: setting["reveals"] for setting in away["settings"]}
        self.assertEqual(reveals, {"password": True, "note": False})
        self.assertEqual(away, here)
