"""The mock service of the display tests and the service agree on what is taken and refused.

The tests of the display run against display/tests/mock_service.py. Where the mock lets pass
what the service refuses, the display can rely on an answer it never gets on the device (a
report the service refuses with 400 is dropped by the display without a word). The mock calls
the checks of the service (display/tests/mock_checks.py). This test holds the names together
that both sides spell out themselves.
"""

from __future__ import annotations

import re
import unittest
from typing import Any

from display.tests import mock_checks, mock_service, mock_settings
from service.frame_service.api_v2.settings import ACCEPTED
from service.frame_service.plugins.manager import DISPLAY_FAILURES
from tests.lib.paths import REPO

REPORTED_REASON = re.compile(r'partFailed\([^,]+,\s*"([a-z]+)"\)')
DEVICE_ACTION = re.compile(r'"([a-z]+)":\s*app\.[a-z.]+,')


class DisplayMockContractTest(unittest.TestCase):
    """What the display sends and the mock takes is what the service takes."""

    def test_reasons_the_display_reports_are_those_the_service_knows(self) -> None:
        catalog = (REPO / "display/qml/app/PluginCatalog.qml").read_text(encoding="utf-8")
        reported = set(REPORTED_REASON.findall(catalog))
        self.assertEqual(reported, set(DISPLAY_FAILURES))

    def test_the_mock_places_every_setting_the_service_accepts(self) -> None:
        self.assertEqual(set(mock_settings.SETTINGS), set(ACCEPTED))

    def test_the_mock_knows_the_actions_of_the_device(self) -> None:
        routes = (REPO / "service/frame_service/api_v2/routes.py").read_text(encoding="utf-8")
        start = routes.index("def post_device")
        actions = set(DEVICE_ACTION.findall(routes[start : routes.index("\ndef ", start + 1)]))
        self.assertEqual(actions, set(mock_checks.DEVICE_ACTIONS))

    def test_a_report_the_service_refuses_is_refused_by_the_mock(self) -> None:
        plugins: list[dict[str, Any]] = [{"id": "clock"}]
        taken: list[dict[str, Any]] = [
            {"detail": "clock"},
            {"detail": None, "photo": None},
            {"failed": {"plugin": "clock", "reason": "blocked"}},
        ]
        refused: list[dict[str, Any]] = [
            {"detail": "nothing"},
            {"photo": 7},
            {"failed": {"plugin": "clock", "reason": "slow"}},
            {"failed": {"plugin": "nothing", "reason": "load"}},
            {"failed": "clock"},
        ]
        for body in taken:
            self.assertIsNone(mock_checks.report(body, plugins), body)
        for body in refused:
            answer = mock_checks.report(body, plugins)
            self.assertEqual(answer[0] if answer else None, 400, body)

    def test_the_mock_lists_where_a_plugin_runs_as_the_service_does(self) -> None:
        world = mock_service.World()
        cast = ["clock", "waste", "abroad", "faraway"]
        world.reset({"only": cast})
        state = world.state()
        found = {plugin["id"]: plugin["availability"] for plugin in state["plugins"]}
        self.assertEqual(
            found,
            {"clock": "worldwide", "waste": "local", "abroad": "elsewhere", "faraway": "elsewhere"},
        )
        self.assertEqual(state["context"]["country_name"], "Deutschland")
        refused = world.act("/api/v2/plugins/abroad", {"enabled": True})
        status, answer = refused if refused is not None else (200, {"error": {"code": ""}})
        self.assertEqual((status, answer["error"]["code"]), (422, "not_available_here"))
        world.reset({"only": cast, "plugins": {"abroad": {"availability": "local"}}})
        self.assertEqual(world.state()["plugins"][2]["availability"], "local", "a scenario rules")
        self.assertIsNone(
            world.act("/api/v2/plugins/abroad", {"enabled": True}), "and is not refused then"
        )
        world.reset({"only": cast, "plugins": {"clock": {"availability": "elsewhere"}}})
        self.assertIsNotNone(
            world.act("/api/v2/plugins/clock", {"enabled": True}), "nor the other way round"
        )
