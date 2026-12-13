"""What the surfaces learn of the updates (`device.update`), read from the files of the system."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from service.frame_service.system import update_files as names
from service.frame_service.system.update_status import HINT_S, UpdateStatus
from tests.lib.temp import temp_dir

NOW = 1_800_000_000


class StatusCase(unittest.TestCase):
    """A sealed device below a test directory: data area, /run/aludra, the switch program."""

    def setUp(self) -> None:
        root = temp_dir(self)
        self.data, self.run_dir = root / "data", root / "run"
        self.update = self.data / "update"
        self.update.mkdir(parents=True)
        self.run_dir.mkdir()
        self.switch = root / "sbin/aludra-update-switch"
        self.switch.parent.mkdir()
        self.switch.touch()
        self.version_file = root / "system-version"
        self.version_file.write_text("1.2\n")
        self.status = UpdateStatus(self.data, self.run_dir, self.version_file, self.switch)
        self.status.now = lambda: NOW

    def put(self, name: str, content: dict[str, Any], folder: Path | None = None) -> None:
        """Write a file as the system writes it."""
        (folder or self.update).joinpath(name).write_text(json.dumps(content) + "\n")

    def fields(self) -> dict[str, Any]:
        return self.status.fields()


class OldLayoutTest(StatusCase):
    """A device of the old layout takes no updates, whatever lies on its data area."""

    def test_nothing_but_the_version(self) -> None:
        self.switch.unlink()
        self.put(names.PENDING, {"slot": "B", "version": "1.3"})
        found = self.fields()
        self.assertFalse(found["installable"])
        self.assertEqual(found["version"], "1.2")
        told = {k for k, v in found.items() if v is not None}
        self.assertEqual(told, {"installable", "version", "channel_shown"})
        self.assertFalse(found["channel_shown"])


class SealedTest(StatusCase):
    """What the sealed system wrote, as the state shows it."""

    def test_a_fresh_device(self) -> None:
        found = self.fields()
        self.assertTrue(found["installable"])
        self.assertEqual((found["automatic"], found["channel"]), ("install", "stable"))
        for key in ("busy", "check", "waiting", "available", "last", "card", "own", "question"):
            self.assertIsNone(found[key], key)

    def test_a_waiting_update_is_asked_about_until_chosen(self) -> None:
        self.put(names.PENDING, {"slot": "B", "version": "1.3", "project": True})
        found = self.fields()
        self.assertEqual(
            found["waiting"], {"version": "1.3", "when": "tonight", "later_until": None, "tries": 0}
        )
        self.assertEqual(found["question"], {"version": "1.3", "ready": True})
        self.put(names.CHOICE, {"version": "1.3", "when": "later", "at": NOW})
        found = self.fields()
        self.assertEqual(found["waiting"]["when"], "later")
        self.assertIsNone(found["question"], "chosen: not asked again")
        self.put(names.PENDING, {"slot": "B", "version": "1.4"})
        self.assertEqual(self.fields()["question"], {"version": "1.4", "ready": True})

    def test_later_ends_after_seven_days(self) -> None:
        self.put(names.PENDING, {"slot": "B", "version": "1.3"})
        self.put(names.CHOICE, {"version": "1.3", "when": "later", "at": NOW - names.LATER_S + 60})
        found = self.fields()
        self.assertEqual(found["waiting"]["when"], "later")
        self.assertEqual(found["waiting"]["later_until"], NOW + 60)
        self.status.now = lambda: NOW + 60
        found = self.fields()
        self.assertEqual(found["waiting"]["when"], "tonight", "seven days later: tonight")
        self.assertIsNone(found["waiting"]["later_until"])
        self.assertIsNone(found["question"], "the same version is not asked about again")

    def test_the_hint_goes_with_a_touch(self) -> None:
        self.put(names.RESULT, {"result": "updated", "version": "1.3", "at": NOW - 600})
        self.assertIsNotNone(self.fields()["hint"])
        names.see_hint(self.update, NOW - 600)
        self.assertIsNone(self.fields()["hint"], "put away by a touch")
        self.put(names.RESULT, {"result": "fell_back", "version": "1.4", "at": NOW - 60})
        self.assertEqual(self.fields()["hint"], {"kind": "fell_back", "version": "1.4"})

    def test_the_channel_shown(self) -> None:
        self.assertFalse(self.fields()["channel_shown"], "hidden at first")
        names.choose_settings(self.update, "stable", "install", shown=True)
        self.assertTrue(self.fields()["channel_shown"])
        names.choose_settings(self.update, "stable", "notify")
        self.assertTrue(self.fields()["channel_shown"], "a later choice keeps the reveal")
        (self.update / names.SETTINGS).unlink()
        names.choose_settings(self.update, "beta", "install")
        self.assertTrue(self.fields()["channel_shown"], "always with Beta")

    def test_a_version_only_told_of(self) -> None:
        self.put(
            names.CHECK, {"result": "available", "version": "1.3", "security": True, "at": NOW}
        )
        found = self.fields()
        self.assertEqual(found["available"], {"version": "1.3", "security": True})
        self.assertEqual(found["question"], {"version": "1.3", "ready": False})
        self.assertEqual(found["check"]["result"], "available")
        self.version_file.write_text("1.3\n")
        self.assertIsNone(self.fields()["available"], "installed since")

    def test_the_channel_states(self) -> None:
        for result in ("up_to_date", "waiting_for_time", "channel_expired", "unreachable"):
            self.put(names.CHECK, {"result": result, "at": NOW})
            found = self.fields()
            self.assertEqual(found["check"]["result"], result)
            self.assertIsNone(found["available"])

    def test_after_an_update_and_after_falling_back(self) -> None:
        self.put(names.RESULT, {"result": "updated", "version": "1.3", "at": NOW - 600})
        found = self.fields()
        self.assertEqual(found["last"], {"result": "updated", "version": "1.3", "at": NOW - 600})
        self.assertEqual(found["hint"], {"kind": "updated", "version": "1.3"})
        self.put(names.RESULT, {"result": "fell_back", "version": "1.4", "at": NOW - HINT_S - 1})
        found = self.fields()
        self.assertEqual(found["last"]["result"], "fell_back")
        self.assertIsNone(found["hint"], "a day later the frame says no more")
        self.put(names.RESULT, {"result": "try_again", "version": "1.4", "at": NOW})
        self.assertIsNone(self.fields()["hint"], "tried again tonight: nothing to tell yet")

    def test_busy_and_its_end(self) -> None:
        busy = {"what": "installing", "version": "1.3", "source": "card", "since": NOW - 60}
        self.put(names.BUSY, busy, self.run_dir)
        self.assertEqual(
            self.fields()["busy"], {"what": "installing", "version": "1.3", "source": "card"}
        )
        self.put(names.BUSY, busy | {"since": NOW - 6 * 3600}, self.run_dir)
        self.assertIsNone(self.fields()["busy"], "left by a program that did not end")

    def test_the_bundle_on_the_card(self) -> None:
        self.status.card_bundles = ("aludra-1.3.raucb",)
        self.assertEqual(
            self.fields()["card"], {"file": "aludra-1.3.raucb", "version": None, "result": None}
        )
        self.put(
            names.CARD,
            {"file": "aludra-1.3.raucb", "version": "1.3", "result": "available"},
            self.run_dir,
        )
        found = self.fields()
        self.assertEqual(found["card"]["result"], "available")
        self.assertEqual(found["hint"], {"kind": "card", "version": "1.3"})
        self.status.card_bundles = ()
        self.assertIsNone(self.fields()["card"], "the card was taken out")

    def test_the_developer_option_is_shown(self) -> None:
        (self.update / "own-source").write_text("https://updates.example.org\n")
        (self.update / "own-keys").mkdir()
        (self.update / "own-keys/root.pem").write_text("x")
        self.assertEqual(self.fields()["own"], {"source": "https://updates.example.org", "keys": 1})

    def test_damaged_files_count_as_none(self) -> None:
        for name in (names.PENDING, names.CHECK, names.RESULT, names.SETTINGS, names.CHOICE):
            (self.update / name).write_text("{")
        found = self.fields()
        self.assertEqual(found["automatic"], "install")
        self.assertIsNone(found["check"])
        self.assertIsNone(found["waiting"])

    def test_the_settings_as_check_reads_them(self) -> None:
        names.choose_settings(self.update, "beta", "notify")
        stored = json.loads((self.update / names.SETTINGS).read_text())
        self.assertEqual(stored, {"channel": "beta", "automatic": "notify"})
        self.assertEqual((self.fields()["channel"], self.fields()["automatic"]), ("beta", "notify"))


if __name__ == "__main__":
    unittest.main()
