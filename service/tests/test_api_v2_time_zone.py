"""The time zone through the API: the zones on offer, choosing one, what the state says."""

from __future__ import annotations

from typing import Any

from service.tests.api_support import ApiCase


class TimeZoneTest(ApiCase):
    """`time_zone` is a core setting. The service runs in the zone at once."""

    def choose(self, name: object) -> tuple[int, Any]:
        return self.post("/api/v2/settings", {"time_zone": name})

    def test_zones_on_offer(self) -> None:
        status, answer, _ = self.get("/api/v2/time-zones")
        self.assertEqual(status, 200)
        self.assertIn("Europe/Berlin", answer["zones"])
        self.assertIn("America/New_York", answer["zones"])
        self.assertNotIn("Etc/UTC", answer["zones"])

    def test_the_default_is_berlin(self) -> None:
        state = self.state()
        self.assertEqual(
            (state["device"]["time_zone"], state["time"]["zone"]), ("Europe/Berlin",) * 2
        )

    def test_choosing_a_zone(self) -> None:
        self.addCleanup(self.choose, "Europe/Berlin")
        revision = self.state()["revision"]
        status, state = self.choose("America/New_York")
        self.assertEqual(status, 200)
        self.assertEqual(state["device"]["time_zone"], "America/New_York")
        self.assertEqual(state["time"]["zone"], "America/New_York", "applied at once")
        self.assertGreater(state["revision"], revision, "the surfaces learn of it")
        self.assertEqual(self.stored_settings()["core"]["time_zone"], "America/New_York")

    def test_what_is_no_zone_is_refused(self) -> None:
        for name in ("Mars/Olympus_Mons", "Etc/UTC", "", 5, None):
            status, answer = self.choose(name)
            self.assertEqual((status, answer["error"]["code"]), (400, "invalid_setting"), name)
        self.assertEqual(self.state()["device"]["time_zone"], "Europe/Berlin")
