"""The battery watch: warnings, the charger that is too weak, and switching off when empty.

The power supplies are imitated as folders the way the kernel lists them (the Winpad X9 has
`axp288_fuel_gauge`, type Battery, and `axp288_charger`, type USB). Times are invented.
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service import journal
from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.system import battery, boot_record
from service.frame_service.system.battery import BatteryJudge, BatteryWatch, Reading, read_supplies
from tests.lib.temp import temp_dir

DEVICES = Path(__file__).resolve().parents[1] / "devices"
MINUTE = 60.0


def on_battery(percent: int) -> Reading:
    """The charger is not plugged in."""
    return Reading(percent, "Discharging", adapter=False)


def plugged(percent: int, status: str = "Charging") -> Reading:
    """The charger is plugged in. The kernel says `status`."""
    return Reading(percent, status, adapter=True)


class Supplies:
    """Folders of invented power supplies."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.pattern = str(root / "*")

    def write(self, name: str, **values: str) -> None:
        folder = self.root / name
        folder.mkdir(parents=True, exist_ok=True)
        for key, value in values.items():
            (folder / key).write_text(value + "\n")

    def tablet(self, percent: int, status: str, online: bool) -> None:
        self.write("axp288_charger", type="USB", online="1" if online else "0")
        self.write("axp288_fuel_gauge", type="Battery", capacity=str(percent), status=status)


class ReadTest(unittest.TestCase):
    """What the files of the power supplies say."""

    def setUp(self) -> None:
        self.supplies = Supplies(temp_dir(self))

    def read(self) -> Reading | None:
        return read_supplies(self.supplies.pattern)

    def test_the_tablet_charging_discharging_and_full(self) -> None:
        self.supplies.tablet(87, "Charging", online=True)
        self.assertEqual(self.read(), Reading(87, "Charging", adapter=True))
        self.supplies.tablet(40, "Discharging", online=False)
        self.assertEqual(self.read(), Reading(40, "Discharging", adapter=False))
        self.supplies.tablet(100, "Full", online=True)
        self.assertEqual(self.read(), Reading(100, "Full", adapter=True))

    def test_without_a_battery_there_is_nothing(self) -> None:
        self.assertIsNone(self.read(), "no supplies at all")
        self.supplies.write("ADP1", type="Mains", online="1")
        self.assertIsNone(self.read(), "a computer on mains only")
        self.supplies.write("BAT0", type="Battery", capacity="unknown", status="Discharging")
        self.assertIsNone(self.read(), "a charge that is no number")

    def test_without_online_the_status_tells_of_the_charger(self) -> None:
        for status, adapter in (
            ("Charging", True),
            ("Full", True),
            ("Not charging", True),
            ("Discharging", False),
        ):
            self.supplies.write("BAT0", capacity="50", status=status)
            self.assertEqual(self.read(), Reading(50, status, adapter), status)


class Judgement:
    """Readings for a judge, one every half minute unless said otherwise."""

    def __init__(self) -> None:
        self.judge = BatteryJudge()
        self.now = 0.0

    def add(self, reading: Reading | None, after_s: float = battery.READ_INTERVAL_S) -> bool:
        self.now += after_s
        return self.judge.add(reading, self.now)

    @property
    def warning(self) -> str | None:
        return self.judge.warning


class WarningTest(unittest.TestCase):
    """The warning of a low battery, and of a charger that is too weak."""

    def setUp(self) -> None:
        self.steps = Judgement()

    def test_low_comes_at_15_percent_and_goes_with_charging(self) -> None:
        self.steps.add(on_battery(16))
        self.assertIsNone(self.steps.warning)
        self.steps.add(on_battery(15))
        self.assertEqual(self.steps.warning, "low")
        self.steps.add(plugged(15))
        self.assertIsNone(self.steps.warning, "gone at once when charging")
        self.steps.add(on_battery(15))
        self.assertEqual(self.steps.warning, "low", "back when the charger is pulled out")

    def test_low_does_not_waver_with_the_fuel_gauge(self) -> None:
        for percent in (15, 16, 17, 16, 17):
            self.steps.add(on_battery(percent))
            self.assertEqual(self.steps.warning, "low", percent)
        self.steps.add(on_battery(18))
        self.assertIsNone(self.steps.warning)
        self.steps.add(on_battery(16))
        self.assertIsNone(self.steps.warning, "and does not come back above 15 %")

    def test_a_charger_that_pauses_when_full_is_not_too_weak(self) -> None:
        for percent in (100, 100, 99, 98, 98):
            self.steps.add(plugged(percent, "Full"), after_s=15 * MINUTE)
            self.assertIsNone(self.steps.warning, percent)

    def test_too_weak_after_a_loss_of_three_points_in_half_an_hour(self) -> None:
        for percent in (60, 60, 59, 58):
            self.steps.add(plugged(percent), after_s=10 * MINUTE)
            self.assertIsNone(self.steps.warning, percent)
        self.steps.add(plugged(57), after_s=10 * MINUTE)
        self.assertEqual(self.steps.warning, "weak_charger")

    def test_a_quick_loss_counts_only_once_half_an_hour_has_passed(self) -> None:
        self.steps.add(plugged(60))
        self.steps.add(plugged(56), after_s=5 * MINUTE)
        self.assertIsNone(self.steps.warning)
        self.steps.add(plugged(56), after_s=25 * MINUTE)
        self.assertEqual(self.steps.warning, "weak_charger")

    def test_too_weak_goes_only_when_the_battery_clearly_gains(self) -> None:
        self.sink_with_charger()
        self.steps.add(plugged(51))
        self.assertEqual(self.steps.warning, "weak_charger", "one point up is no recovery")
        self.steps.add(plugged(52))
        self.assertIsNone(self.steps.warning)
        self.steps.add(plugged(51), after_s=10 * MINUTE)
        self.assertIsNone(self.steps.warning, "and it is watched afresh from here")

    def test_too_weak_goes_when_the_charger_is_pulled_out(self) -> None:
        self.sink_with_charger(to=14)
        self.steps.add(on_battery(14))
        self.assertEqual(self.steps.warning, "low")
        self.steps.add(on_battery(40))
        self.assertIsNone(self.steps.warning)

    def test_too_weak_is_said_instead_of_low(self) -> None:
        self.sink_with_charger(to=12)
        self.assertEqual(self.steps.warning, "weak_charger")

    def test_without_a_battery_no_warning(self) -> None:
        self.steps.add(on_battery(10))
        self.steps.add(None)
        self.assertIsNone(self.steps.warning)

    def sink_with_charger(self, to: int = 50) -> None:
        self.steps.add(plugged(to + 4))
        self.steps.add(plugged(to), after_s=30 * MINUTE)
        self.assertEqual(self.steps.warning, "weak_charger")


class ShutdownTest(unittest.TestCase):
    """Switched off at 5 % or less when nothing charges, after an announcement of a minute."""

    def setUp(self) -> None:
        self.steps = Judgement()

    def test_two_readings_then_a_minute_then_off(self) -> None:
        self.assertFalse(self.steps.add(on_battery(5)))
        self.assertEqual(self.steps.warning, "low", "one reading confirms nothing")
        self.assertFalse(self.steps.add(on_battery(5)))
        self.assertEqual(self.steps.warning, "shutdown")
        self.assertFalse(self.steps.add(on_battery(4)), "half a minute later: not yet")
        self.assertTrue(self.steps.add(on_battery(4)), "a minute after the announcement")

    def test_one_odd_reading_switches_nothing_off(self) -> None:
        for percent in (5, 6, 5, 6, 5, 6):
            self.assertFalse(self.steps.add(on_battery(percent)))
            self.assertNotEqual(self.steps.warning, "shutdown")

    def test_plugging_in_calls_it_off(self) -> None:
        self.steps.add(on_battery(5))
        self.steps.add(on_battery(5))
        self.assertFalse(self.steps.add(plugged(5)))
        self.assertIsNone(self.steps.warning)
        for _ in range(10):
            self.assertFalse(self.steps.add(plugged(5)))

    def test_never_while_charging(self) -> None:
        for percent in (1, 1, 2, 2, 3, 3, 3):
            self.assertFalse(self.steps.add(plugged(percent)))
            self.assertIsNone(self.steps.warning)

    def test_never_without_a_battery(self) -> None:
        for reading in (on_battery(3), None, None, None):
            self.assertFalse(self.steps.add(reading))
        self.assertIsNone(self.steps.warning)

    def test_a_charger_too_weak_does_not_save_it(self) -> None:
        # The kernel says "Charging", yet the charger gives less than the frame uses.
        for percent in (7, 6, 5, 5):
            self.assertFalse(self.steps.add(plugged(percent), after_s=5 * MINUTE))
        self.assertEqual(self.steps.warning, "shutdown")
        self.assertTrue(self.steps.add(plugged(4), after_s=MINUTE))


class WatchTest(unittest.TestCase):
    """The watch reads the files, tells of changes and switches off once."""

    def setUp(self) -> None:
        self.supplies = Supplies(temp_dir(self))
        self.now = 0.0
        self.switched: list[Reading] = []
        self.changes = 0
        self.watch = BatteryWatch(self.supplies.pattern, self.switched.append, lambda: self.now)
        self.watch.changed = self.count_change

    def count_change(self) -> None:
        self.changes += 1

    def check(self, percent: int, status: str = "Discharging", online: bool = False) -> None:
        self.supplies.tablet(percent, status, online)
        self.now += battery.READ_INTERVAL_S
        with mock.patch.object(journal, "log"):
            self.watch.check()

    def test_empty_battery_switches_off_once(self) -> None:
        self.check(20)
        self.assertEqual((self.watch.warning(), self.changes), (None, 0))
        self.check(15)
        self.assertEqual((self.watch.warning(), self.changes), ("low", 1))
        for _ in range(3):
            self.check(5)
        self.assertEqual(self.watch.warning(), "shutdown")
        self.assertEqual(self.switched, [])
        self.check(5)
        self.check(4)
        self.assertEqual(self.switched, [Reading(5, "Discharging", adapter=False)])
        self.assertEqual(self.changes, 2, "low, then shutdown")

    def test_a_shutdown_that_did_not_happen_is_asked_for_again(self) -> None:
        for _ in range(4):
            self.check(5)  # two readings, a minute of notice, then asked for once
        self.assertEqual(len(self.switched), 1)
        waited = battery.SHUTDOWN_RETRY_S // battery.READ_INTERVAL_S
        for _ in range(waited - 1):
            self.check(4)
        self.assertEqual(len(self.switched), 1, "not before the retry time")
        self.check(4)
        self.assertEqual(self.switched[1:], [Reading(4, "Discharging", adapter=False)])
        self.check(4, "Charging", online=True)
        for _ in range(waited * 2):
            self.check(5, "Charging", online=True)
        self.assertEqual(len(self.switched), 2, "the charger calls it off")

    def test_charging_never_switches_off(self) -> None:
        for _ in range(10):
            self.check(3, "Charging", online=True)
        self.assertEqual((self.watch.warning(), self.switched), (None, []))

    def test_another_device_without_a_battery(self) -> None:
        self.supplies.write("ADP1", type="Mains", online="0")
        self.supplies.write("ucsi-source-psy", type="USB", status="Discharging")
        for _ in range(10):
            self.now += battery.READ_INTERVAL_S
            self.watch.check()
        self.assertEqual((self.watch.warning(), self.switched, self.changes), (None, [], 0))


class StateTest(unittest.TestCase):
    """The warning stands in the state of API version 2, next to the charge."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.supplies = Supplies(self.folder / "supply")
        content = json.loads((DEVICES / "odys-winpad-x9.json").read_text(encoding="utf-8"))
        description = self.folder / "tablet.json"
        description.write_text(json.dumps({**content, "battery": self.supplies.pattern}))
        values = {"ALUDRA_TEST": str(self.folder / "data"), "ALUDRA_DEVICE": str(description)}
        with mock.patch.dict(os.environ, values):
            self.app = App(Paths.from_environment())
        # the test machine has no clock service to ask
        patch = mock.patch.object(self.app.clock, "synchronised", return_value=True)
        patch.start()
        self.addCleanup(patch.stop)

    def battery_of_state(self) -> object:
        self.app.status.forget()
        with mock.patch.object(journal, "log"):
            self.app.battery.check()
        return self.app.state.current()["device"]["battery"]

    def test_battery_in_the_state(self) -> None:
        self.supplies.tablet(80, "Charging", online=True)
        expected: dict[str, object] = {"percent": 80, "charging": True, "warning": None}
        self.assertEqual(self.battery_of_state(), expected)
        self.supplies.tablet(12, "Discharging", online=False)
        expected = {"percent": 12, "charging": False, "warning": "low"}
        self.assertEqual(self.battery_of_state(), expected)

    def test_the_boot_record_learns_of_the_empty_battery(self) -> None:
        self.supplies.tablet(5, "Discharging", online=False)
        self.app.boot_record.record_start()
        self.battery_of_state()
        self.assertEqual(boot_record.read_end(self.app.paths.data), {}, "one reading: nothing")
        self.assertEqual(self.battery_of_state()["warning"], "shutdown")  # type: ignore[index]
        self.assertEqual(boot_record.read_end(self.app.paths.data)["end"], "battery_empty")
        with (
            mock.patch.object(journal, "log"),
            mock.patch.object(self.app.power, "shutdown_now") as off,
        ):
            self.app._battery_empty(Reading(5, "Discharging", adapter=False))
        off.assert_called_once_with()
        self.app.boot_record.note_stopped()  # systemd on the way down
        self.assertEqual(boot_record.read_end(self.app.paths.data)["end"], "battery_empty")

    def test_no_battery_in_the_state(self) -> None:
        self.supplies.write("axp288_charger", type="USB", online="1")
        self.assertIsNone(self.battery_of_state())


if __name__ == "__main__":
    unittest.main()
