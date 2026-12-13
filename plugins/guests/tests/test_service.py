"""The plugin in a running service (test mode): the code stays on the device.

The code is the password in readable form, so plugin.json names it under `reveals`. Here the
real service runs the real plugin: the display on the device (with its token) gets `data`, a
paired phone or computer (from another address) gets the plugin with `data: null` and
`local_only: true`, from which the page for the phone makes its note that the widget is only
to be seen on the frame. A request "from another device" comes from a second address of this
machine (service/tests/test_api_v2_reveals.py). Without one those tests are skipped.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar

from service.tests import qr_reading as reading
from service.tests.test_api_v2_reveals import Elsewhere
from tests.lib.checks import CheckCase
from tests.lib.stack import ServiceStack
from tests.lib.waiting import wait_until

NAME = "Gaeste-Beispiel"
PASSWORD = "sonne-mond-sterne"  # noqa: S105 - invented, the secret this test follows
SETTINGS = {"ssid": NAME, "password": PASSWORD, "show_password": True}


class CodeStaysOnTheDevice(CheckCase):
    """Only the display on the device gets the code and the password."""

    stack: ClassVar[ServiceStack]
    elsewhere: ClassVar[Elsewhere]

    @classmethod
    def setUpClass(cls) -> None:
        """Start the new service and switch the plugin on with an invented network."""
        cls.stack = ServiceStack(wait_for_sources=False)
        cls.addClassCleanup(cls.stack.close)
        cls.elsewhere = Elsewhere(cls.stack.client)
        origin = {"Origin": f"http://{cls.stack.client.authority}"}
        changes = {"enabled": True, "settings": SETTINGS}
        status, answer = cls.stack.client.post("/api/v2/plugins/guests", changes, origin)
        if status != 200:
            raise AssertionError(f"the settings were refused: {status} {answer}")
        if not wait_until(lambda: cls.here()["status"] == "ok", timeout=30):
            raise AssertionError(f"the plugin did not fetch: {cls.here()}\n{cls.stack.log()}")

    @classmethod
    def here(cls) -> dict[str, Any]:
        """Return the plugin as the display on the device gets it."""
        state = cls.stack.client.get("/api/v2/state")[1]
        found: dict[str, Any] = next(entry for entry in state["plugins"] if entry["id"] == "guests")
        return found

    def away(self) -> tuple[dict[str, Any], str]:
        """Return the plugin as another device gets it, and that whole state as text."""
        if not self.elsewhere.usable:
            self.skipTest("this machine offers no second address to ask the service from")
        status, state = self.elsewhere.request("GET", "/api/v2/state")
        self.assertEqual(status, 200)
        found: dict[str, Any] = next(entry for entry in state["plugins"] if entry["id"] == "guests")
        return found, json.dumps(state)

    def test_the_display_on_the_device_gets_the_code(self) -> None:
        here = self.here()
        self.assertIs(here["local_only"], True)
        self.assertIs(here["settings"]["password"], True, "the setting itself stays a secret")
        self.assertEqual(here["data"]["wifi"]["password"], PASSWORD, "asked for with show_password")
        said = reading.read(here["data"]["qr"]["rows"]).content.decode("utf-8")
        self.assertEqual(said, f"WIFI:T:WPA;S:{NAME};P:{PASSWORD};;")

    def test_another_device_gets_neither_code_nor_password(self) -> None:
        away, state = self.away()
        self.assertEqual((away["local_only"], away["data"], away["status"]), (True, None, "ok"))
        self.assertNotIn(PASSWORD, state)
        self.assertNotIn(self.here()["data"]["qr"]["rows"][10], state)
        self.assertEqual({**away, "data": self.here()["data"]}, self.here(), "nothing else differs")

    def test_every_surface_is_told_that_the_password_becomes_visible(self) -> None:
        self.away()
        described = self.elsewhere.request("GET", "/api/v2/plugins/guests/describe")[1]
        reveals = {setting["key"]: setting["reveals"] for setting in described["settings"]}
        self.assertEqual({key for key, shown in reveals.items() if shown}, {"password"})
        self.assertNotIn(PASSWORD, json.dumps(described))
        self.assertIsNone(described["interval_s"], "calculated on changes only")

    def test_without_a_name_the_plugin_says_what_is_missing(self) -> None:
        origin = {"Origin": f"http://{self.stack.client.authority}"}
        self.addCleanup(
            self.stack.client.post, "/api/v2/plugins/guests", {"settings": SETTINGS}, origin
        )
        self.stack.client.post("/api/v2/plugins/guests", {"settings": {"ssid": ""}}, origin)
        self.assertTrue(
            wait_until(lambda: self.here()["status"] == "setup", timeout=30), self.here()
        )
        self.assertIn("Namen des Netzes", self.here()["message"])
        self.assertIsNone(self.here()["data"])
