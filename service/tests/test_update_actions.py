"""What a surface can ask of the updates (look, choose when, the card), and how the switch obeys."""

from __future__ import annotations

import json
import subprocess
import time
import unittest
from typing import Any

from service.frame_service.settings import defaults
from service.frame_service.system import update_files as names
from service.frame_service.system.battery import Reading
from service.frame_service.system.update_actions import UpdateActions, UpdateRefusedError
from service.frame_service.system.update_switch import UpdateSwitch
from service.tests.test_update_status import NOW, StatusCase

PLUGGED = Reading(80, "Charging", adapter=True)
ON_BATTERY = Reading(80, "Discharging", adapter=False)


class Manager:
    """Notes the units it is asked to start."""

    def __init__(self) -> None:
        self.started: list[str] = []

    def control(self, *arguments: str) -> None:
        self.started.append(" ".join(arguments))


class ActionsCase(StatusCase):
    """The actions over a sealed device. Switching is counted, not done."""

    def setUp(self) -> None:
        super().setUp()
        self.manager = Manager()
        self.reading: Reading | None = PLUGGED
        self.switches = 0
        self.actions = UpdateActions(
            self.status,
            self.manager,  # type: ignore[arg-type]
            lambda: self.reading,
            self.count_switch,
        )

    def count_switch(self) -> bool:
        self.switches += 1
        return True

    def refused(self, call: Any) -> str:
        with self.assertRaises(UpdateRefusedError) as caught:
            call()
        return caught.exception.code

    def chosen(self) -> dict[str, Any]:
        content: dict[str, Any] = json.loads((self.update / names.CHOICE).read_text())
        return content


class ActionsTest(ActionsCase):
    """Each action, and what it leaves for the system."""

    def test_the_old_layout_refuses_everything(self) -> None:
        self.switch.unlink()
        for call in (self.actions.look, lambda: self.actions.choose("now"), self.actions.from_card):
            self.assertEqual(self.refused(call), "update_unavailable")
        self.assertEqual(
            self.refused(lambda: self.actions.settings("beta", None)), "update_unavailable"
        )
        self.assertEqual(self.manager.started, [])
        self.assertFalse((self.update / names.SETTINGS).exists())

    def test_look_now(self) -> None:
        self.actions.look()
        self.assertEqual(self.manager.started, ["start aludra-update@look.service"])
        self.put(names.BUSY, {"what": "looking", "since": NOW}, self.run_dir)
        self.assertEqual(self.refused(self.actions.look), "update_busy")

    def test_nothing_to_choose_for(self) -> None:
        self.assertEqual(self.refused(lambda: self.actions.choose("tonight")), "nothing_waits")

    def test_tonight_and_later(self) -> None:
        self.put(names.PENDING, {"slot": "B", "version": "1.3"})
        self.actions.choose("later")
        self.assertEqual((self.chosen()["version"], self.chosen()["when"]), ("1.3", "later"))
        self.actions.choose("tonight")
        self.assertEqual(self.chosen()["when"], "tonight")
        self.assertEqual((self.switches, self.manager.started), (0, []))

    def test_now_on_the_charger_switches(self) -> None:
        self.put(names.PENDING, {"slot": "B", "version": "1.3"})
        self.actions.choose("now")
        deadline = time.monotonic() + 5
        while self.switches == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.switches, 1)

    def test_now_without_the_charger_waits_for_the_night(self) -> None:
        self.put(names.PENDING, {"slot": "B", "version": "1.3"})
        self.reading = ON_BATTERY
        self.assertEqual(self.refused(lambda: self.actions.choose("now")), "not_on_power")
        self.assertEqual(self.chosen()["when"], "tonight", "kept for the night, and answered")
        self.assertEqual(self.switches, 0)

    def test_a_version_only_told_of_is_written_first(self) -> None:
        self.put(names.CHECK, {"result": "available", "version": "1.3", "at": NOW})
        self.actions.choose("tonight")
        self.assertEqual(self.manager.started, ["start aludra-update@install.service"])
        self.assertEqual(self.chosen()["version"], "1.3")
        self.actions.choose("later")
        self.assertEqual(len(self.manager.started), 1, "later: nothing is written")

    def test_the_card(self) -> None:
        self.assertEqual(self.refused(self.actions.from_card), "no_card_update")
        card = self.data.parent / "card"
        card.mkdir()
        (card / "aludra-1.3.raucb").write_bytes(b"bundle")
        self.assertTrue(self.actions.look_at_card(card))
        self.assertEqual(self.manager.started, ["start aludra-update@card-look.service"])
        self.assertFalse(self.actions.look_at_card(card), "the same card: not read again")
        self.put(
            names.CARD,
            {"file": "aludra-1.3.raucb", "version": "1.3", "result": "available"},
            self.run_dir,
        )
        self.actions.from_card()
        self.assertEqual(self.manager.started[-1], "start aludra-update@card.service")
        self.assertEqual(self.chosen()["when"], "tonight", "chosen on the page: no question")

    def test_reveal_and_touch(self) -> None:
        self.actions.show_channel()
        self.assertTrue(names.channel_shown(self.update))
        self.assertEqual(names.chosen(self.update), ("stable", "install"))
        self.actions.hint_seen()  # nothing to put away: nothing noted
        self.assertFalse((self.update / names.SEEN).exists())
        self.put(names.RESULT, {"result": "updated", "version": "1.3", "at": NOW - 60})
        self.actions.hint_seen()
        self.assertIsNone(self.status.fields()["hint"])

    def test_settings(self) -> None:
        self.actions.settings("beta", None)
        self.assertEqual(names.chosen(self.update), ("beta", "install"))
        self.actions.settings(None, "off")
        self.assertEqual(names.chosen(self.update), ("beta", "off"))
        with self.assertRaises(ValueError):
            self.actions.settings("nightly", None)


class SwitchChoiceTest(ActionsCase):
    """The switch in the night follows what was chosen for the waiting version."""

    def setUp(self) -> None:
        super().setUp()
        self.core: dict[str, Any] = defaults(0)
        self.loop = UpdateSwitch(
            self.data, lambda: self.core, lambda: self.reading, lambda: False, lambda: None
        )
        self.loop.run = lambda command, **_: subprocess.CompletedProcess(command, 0, "", "")
        self.loop.now = lambda: time.struct_time((2026, 11, 30, 14, 0, 0, 0, 334, -1))
        self.put(names.PENDING, {"slot": "B", "version": "1.3"})

    def test_tonight_is_not_in_the_afternoon(self) -> None:
        self.assertFalse(self.loop.due())

    def test_now_needs_the_charger_only(self) -> None:
        names.choose(self.update, "1.3", names.NOW)
        self.assertTrue(self.loop.due())
        self.reading = ON_BATTERY
        self.assertFalse(self.loop.due())

    def test_later_holds_for_seven_days(self) -> None:
        names.choose(self.update, "1.3", names.LATER)
        self.loop.now = lambda: time.struct_time((2026, 11, 30, 3, 0, 0, 0, 334, -1))
        self.assertFalse(self.loop.due())
        week_ago = int(time.time()) - names.LATER_S
        self.put(names.CHOICE, {"version": "1.3", "when": "later", "at": week_ago})
        self.assertTrue(self.loop.due(), "seven days later it starts in the night")
        self.loop.now = lambda: time.struct_time((2026, 11, 30, 14, 0, 0, 0, 334, -1))
        self.assertFalse(self.loop.due(), "but only in the night")
        names.choose(self.update, "1.2", names.LATER)
        self.loop.now = lambda: time.struct_time((2026, 11, 30, 3, 0, 0, 0, 334, -1))
        self.assertTrue(self.loop.due(), "a choice for another version does not count")


if __name__ == "__main__":
    unittest.main()
