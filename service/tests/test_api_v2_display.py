"""Contract test of `POST /api/v2/display`: what the display on the device reports."""

from __future__ import annotations

from typing import Any

from service.tests.api_support import ApiCase


class DisplayReportTest(ApiCase):
    """The route takes the open large view and the photo showing, and refuses nonsense."""

    def test_report_of_the_display(self) -> None:
        photo = self.get("/api/v2/photos")[1]["photos"][0]["id"]
        for body in ({"detail": "weather"}, {"detail": None, "photo": photo}, {"photo": None}, {}):
            self.assertEqual(self.post("/api/v2/display", body), (200, {"ok": True}), body)
        for body in ({"detail": "nothing"}, {"detail": 5}, {"photo": 5}):
            status, answer = self.post("/api/v2/display", body)
            self.assertEqual((status, answer["error"]["code"]), (400, "bad_request"), body)

    def test_display_part_switched_off_by_the_display_is_faulty_until_switched_off(self) -> None:
        self.assertEqual(self.plugin("clock")["status"], "ok")
        report = {"failed": {"plugin": "clock", "reason": "blocked"}}
        self.assertEqual(self.post("/api/v2/display", report), (200, {"ok": True}))
        clock = self.plugin("clock")
        self.assertEqual((clock["status"], clock["enabled"]), ("error", True))
        self.assertEqual(clock["display_failure"], "blocked")
        self.assertIn("blocked the display", clock["message"])
        self.post("/api/v2/plugins/clock", {"enabled": False})
        self.post("/api/v2/plugins/clock", {"enabled": True})
        self.assertEqual(self.plugin("clock")["status"], "ok", "a new chance")
        self.assertIsNone(self.plugin("clock")["display_failure"])
        self.post("/api/v2/display", {"failed": {"plugin": "clock", "reason": "load"}})
        self.assertEqual(self.plugin("clock")["message"], "the display part does not load")
        self.post("/api/v2/plugins/clock", {"enabled": False})  # the service lives on
        self.post("/api/v2/plugins/clock", {"enabled": True})

    def test_failure_reports_that_make_no_sense_are_refused(self) -> None:
        no_texts: tuple[Any, ...] = (
            {"plugin": [], "reason": "load"},
            {"plugin": {"id": "clock"}, "reason": "load"},
            {"plugin": "clock", "reason": ["load"]},
            {"plugin": "clock", "reason": {}},
        )
        senseless = ({"plugin": "nothing", "reason": "load"}, {"plugin": "clock"}, "clock")
        for failed in (*senseless, *no_texts):
            status, answer = self.post("/api/v2/display", {"failed": failed})
            self.assertEqual((status, answer["error"]["code"]), (400, "bad_request"), failed)
        self.assertEqual(self.plugin("clock")["status"], "ok")
