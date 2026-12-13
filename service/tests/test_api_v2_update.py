"""The updates through the API: `device.update` of the state, the actions, who may ask."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from service.tests.api_support import ApiCase


class OldLayoutTest(ApiCase):
    """The service of today's tablets: no second slot, nothing to do about updates."""

    def test_the_state_says_so(self) -> None:
        update = self.state()["device"]["update"]
        self.assertFalse(update["installable"])
        self.assertIsNone(update["question"])

    def test_every_action_is_refused(self) -> None:
        for body in ({"action": "look"}, {"action": "now"}, {"action": "card"}):
            status, answer = self.post("/api/v2/update", body)
            self.assertEqual((status, answer["error"]["code"]), (422, "update_unavailable"), body)
        status, answer = self.post("/api/v2/update/settings", {"automatic": "off"})
        self.assertEqual((status, answer["error"]["code"]), (422, "update_unavailable"))


class SealedTest(ApiCase):
    """A sealed system with a written update waiting for the night."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        switch = data_dir / "sbin/aludra-update-switch"
        switch.parent.mkdir(parents=True, exist_ok=True)
        switch.write_text("#!/bin/sh\nexit 1\n")
        (data_dir / "share").mkdir(exist_ok=True)
        (data_dir / "share/system-version").write_text("1.2\n")
        update = data_dir / "data/update"
        update.mkdir(parents=True, exist_ok=True)
        (update / "pending.json").write_text('{"slot": "B", "version": "1.3", "project": true}\n')
        (update / "check.json").write_text('{"result": "installed", "version": "1.3", "at": 1}\n')

    def update(self) -> dict[str, Any]:
        found: dict[str, Any] = self.state()["device"]["update"]
        return found

    def test_the_waiting_update_and_the_question(self) -> None:
        (self.stack.data_dir / "data/update/choice.json").unlink(missing_ok=True)
        found = self.update()
        self.assertTrue(found["installable"])
        self.assertEqual(found["version"], "1.2")
        self.assertEqual(found["waiting"]["version"], "1.3")
        self.assertEqual(found["check"]["result"], "installed")
        self.assertEqual(found["question"], {"version": "1.3", "ready": True})

    def test_choosing_answers_the_question(self) -> None:
        status, answer = self.post("/api/v2/update", {"action": "later"})
        self.assertEqual((status, answer), (200, {"ok": True}))
        found = self.update()
        self.assertIsNone(found["question"])
        self.assertEqual(found["waiting"]["when"], "later")
        choice = json.loads((self.stack.data_dir / "data/update/choice.json").read_text())
        self.assertEqual((choice["version"], choice["when"]), ("1.3", "later"))
        self.post("/api/v2/update", {"action": "tonight"})
        self.assertEqual(self.update()["waiting"]["when"], "tonight")

    def test_settings_for_the_daily_look(self) -> None:
        status, _ = self.post("/api/v2/update/settings", {"automatic": "notify"})
        self.assertEqual(status, 200)
        stored = json.loads((self.stack.data_dir / "data/update/settings.json").read_text())
        self.assertEqual(stored, {"channel": "stable", "automatic": "notify"})
        self.assertEqual(self.update()["automatic"], "notify")
        for body in ({"automatic": "always"}, {"channel": "nightly"}, {"own_source": "x"}):
            status, answer = self.post("/api/v2/update/settings", body)
            self.assertEqual((status, answer["error"]["code"]), (400, "invalid_setting"), body)

    def test_the_channel_is_revealed_on_the_frame_alone(self) -> None:
        phone = self.client.paired()
        status, answer = phone.post(
            "/api/v2/update", {"action": "show_channel"}, {"Origin": f"http://{phone.authority}"}
        )
        self.assertEqual((status, answer["error"]["code"]), (403, "local_only"))
        status, _ = self.post("/api/v2/update", {"action": "show_channel"})
        self.assertEqual(status, 200)
        self.assertTrue(self.update()["channel_shown"])
        self.assertTrue(phone.state()["device"]["update"]["channel_shown"], "the phone sees it too")

    def test_unknown_actions_and_strangers(self) -> None:
        status, answer = self.post("/api/v2/update", {"action": "downgrade"})
        self.assertEqual((status, answer["error"]["code"]), (400, "unknown_action"))
        stranger = self.client.stranger()
        status, _ = stranger.post(
            "/api/v2/update", {"action": "look"}, {"Origin": f"http://{stranger.authority}"}
        )
        self.assertEqual(status, 401)
        self.assertNotIn("update", stranger.get("/api/v2/state")[1] or {})
