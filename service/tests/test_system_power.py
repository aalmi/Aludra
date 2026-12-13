"""The power button, the effects of changed settings and the device description."""

from __future__ import annotations

import contextlib
import json
import os
import struct
import subprocess
import threading
import time
import unittest
from pathlib import Path
from typing import BinaryIO, Callable
from unittest import mock

from service.frame_service import device, journal
from service.frame_service.app import App
from service.frame_service.device import DeviceError, PowerButton
from service.frame_service.paths import Paths
from service.frame_service.system import button, commands, power
from service.frame_service.system.effects import SettingsEffects
from service.frame_service.system.screen import Screen
from service.frame_service.system.time_zone import TimeZone
from service.tests import system_samples as samples
from service.tests.system_samples import DEFAULTS
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

DEVICES = Path(device.__file__).resolve().parent.parent / "devices"
POWER_KEY = 116
LONG_PRESS_MS = 300
LOGIND = Path(__file__).resolve().parents[2] / "rootfs/etc/systemd/logind.conf.d/aludra.conf"
KEY_EVENT, OTHER_EVENT = 1, 4


class PowerTest(unittest.TestCase):
    """The power button is found by its capability bit. Test mode runs no system command."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        journal._last_note.clear()
        self.manager = samples.RecordingManager()
        pattern = str(self.root / "input" / "event*")
        button = PowerButton(pattern, POWER_KEY, long_press_ms=LONG_PRESS_MS, reports_release=True)
        self.power = power.Power(self.manager, button)

    def input_device(self, name: str, capability_words: str) -> Path:
        folder = self.root / "input" / name
        (folder / "device" / "capabilities").mkdir(parents=True)
        (folder / "device" / "capabilities" / "key").write_text(capability_words + "\n")
        return folder

    def test_power_key_in_capability_words(self) -> None:
        with_key = (
            "10000000000000 0",
            "0 10000000000000 0",
            "3 ff9f207ac14057ff febeffdfffefffff 1",
        )
        without = (
            "0",
            "10000000000000",
            "20000000000000 0",
            "8000000000000 0",
            "10000000000000 0 0",
            "",
        )
        for number, words in enumerate(with_key):
            self.assertTrue(
                self.power._has_power_key(self.input_device(f"event{number}", words)), words
            )
        for number, words in enumerate(without, start=10):
            self.assertFalse(
                self.power._has_power_key(self.input_device(f"event{number}", words)), words
            )

    def test_devices_that_cannot_be_opened_are_skipped(self) -> None:
        self.input_device("event-test-with-key", "10000000000000 0")  # no such node in /dev/input
        self.input_device("event-test-touch", "0 0")
        self.input_device("event-test-odd", "no hex")
        (self.root / "input" / "event-test-bare").mkdir()
        with contextlib.ExitStack() as stack:
            (found, lines) = samples.printed(lambda: self.power._open_buttons(stack))
        self.assertEqual(found, [])
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("power button: ValueError"), lines)

    def test_restart_and_shutdown_ask_the_manager_after_the_answer(self) -> None:
        with mock.patch.object(power, "DELAY_S", 0.2):
            self.power.restart()
            self.assertEqual(self.manager.calls, [], "a moment later, not at once")
            self.assertTrue(wait_until(lambda: self.manager.calls == [("reboot",)], timeout=5))
            self.power.shutdown()
            self.assertTrue(wait_until(lambda: len(self.manager.calls) == 2, timeout=5))
        self.power.shutdown_now()
        self.assertEqual(self.manager.calls, [("reboot",), ("poweroff",), ("poweroff",)])

    def test_test_mode_starts_no_program(self) -> None:
        tested = power.Power(
            commands.SystemManager(test=True), PowerButton("", POWER_KEY, 1000, True)
        )
        with (
            mock.patch.object(subprocess, "Popen") as started,
            mock.patch.object(power, "DELAY_S", 0.05),
        ):
            tested.restart()
            tested.shutdown()
            tested.shutdown_now()
            time.sleep(0.5)  # the delayed calls would have started something by now
            started.assert_not_called()
        # test mode: there is no button, it returns at once
        tested.watch_button(lambda: None, lambda: None)

    def pipe(self) -> tuple[BinaryIO, Callable[[int, int, int], None], Callable[[], None]]:
        """An input device as a pipe: its reading end, a writer of events and a way to unplug it."""
        reading, writing = os.pipe()
        source = os.fdopen(reading, "rb", buffering=0)
        self.addCleanup(source.close)
        unplugged: list[bool] = []

        def event(kind: int, code: int, value: int) -> None:
            os.write(writing, struct.pack(power.EVENT_FORMAT, 0, 0, kind, code, value))

        def unplug() -> None:
            if not unplugged:
                unplugged.append(True)
                os.close(writing)

        self.addCleanup(unplug)
        return source, event, unplug

    def test_only_the_power_key_is_read(self) -> None:
        source, event, _ = self.pipe()
        expected = [((KEY_EVENT, POWER_KEY, 1), [True]), ((KEY_EVENT, POWER_KEY, 0), [False])]
        expected += [((KEY_EVENT, POWER_KEY, 2), []), ((KEY_EVENT, 30, 1), [])]
        expected += [((OTHER_EVENT, POWER_KEY, 1), [])]
        for (kind, code, value), keys in expected:
            event(kind, code, value)
            self.assertEqual(self.power._read_keys([source], None), keys, (kind, code, value))
        self.assertEqual(self.power._read_keys([source], 0.05), [], "nothing came in time")

    def watch(self, source: BinaryIO, told: list[tuple[str, float]]) -> threading.Thread:
        """Watch `source` in a thread, noting each press with its moment in `told`."""
        judge = self.power._judge(
            lambda: told.append(("short", time.monotonic())),
            lambda: told.append(("long", time.monotonic())),
        )
        watcher = threading.Thread(target=self.power._watch, args=([source], judge), daemon=True)
        watcher.start()
        return watcher

    def test_holding_the_button_asks_before_it_is_let_go(self) -> None:
        source, event, unplug = self.pipe()
        told: list[tuple[str, float]] = []
        _, lines = samples.printed(lambda: self.hold_and_let_go(source, event, unplug, told))
        self.assertEqual(lines, ["power button: OSError: input device vanished"])

    def hold_and_let_go(
        self,
        source: BinaryIO,
        event: Callable[[int, int, int], None],
        unplug: Callable[[], None],
        told: list[tuple[str, float]],
    ) -> None:
        watcher = self.watch(source, told)
        pressed = time.monotonic()
        event(KEY_EVENT, POWER_KEY, 1)
        self.assertTrue(wait_until(lambda: told, timeout=5))
        ((kind, moment),) = told
        self.assertEqual(kind, "long", "the button is still held")
        held_s = moment - pressed
        self.assertGreaterEqual(held_s, LONG_PRESS_MS / 1000 - 0.02)
        # Not when it is let go: that would be a second or more later. The bound leaves a
        # busy machine room. The exact moment is the business of the timer in button.py.
        self.assertLess(held_s, LONG_PRESS_MS / 1000 + 0.7, "at the threshold, not later")
        for value in (0, 1, 0):  # let go, then a quick press after the question: short
            event(KEY_EVENT, POWER_KEY, value)
            time.sleep(button.BOUNCE_S * 2)  # apart, or they would be one bouncing press
        self.assertTrue(wait_until(lambda: len(told) == 2, timeout=5))
        self.assertEqual([kind for kind, _ in told], ["long", "short"])
        unplug()
        watcher.join(timeout=5)
        self.assertFalse(watcher.is_alive(), "a vanished device ends the watch")

    def test_press_only_driver_double_press_asks(self) -> None:
        pattern = str(self.root / "input" / "event*")
        press_only = PowerButton(pattern, POWER_KEY, LONG_PRESS_MS, reports_release=False)
        self.power = power.Power(self.manager, press_only)
        source, event, unplug = self.pipe()
        told: list[tuple[str, float]] = []
        watcher = self.watch(source, told)
        event(KEY_EVENT, POWER_KEY, 1)
        self.assertTrue(wait_until(lambda: told, timeout=5))
        time.sleep(LONG_PRESS_MS / 1000 + 0.05)  # held longer than a long press, if it could tell
        self.assertEqual([kind for kind, _ in told], ["short"], "without letting go: still short")
        event(KEY_EVENT, POWER_KEY, 1)
        self.assertTrue(wait_until(lambda: len(told) == 2, timeout=5))
        self.assertEqual([kind for kind, _ in told], ["short", "long"])

        def unplug_and_wait() -> None:
            unplug()
            watcher.join(timeout=5)

        _, lines = samples.printed(unplug_and_wait)
        self.assertEqual(lines, ["power button: OSError: input device vanished"])

    def test_logind_leaves_the_power_key_to_the_service(self) -> None:
        settings = dict(
            line.split("=", 1) for line in LOGIND.read_text().splitlines() if "=" in line
        )
        self.assertEqual(settings.get("HandlePowerKey"), "ignore")
        # Otherwise holding the key switches off after about 5 s without the question. The
        # hardware still switches off after 10 s.
        self.assertEqual(settings.get("HandlePowerKeyLongPress"), "ignore")


class SettingsEffectsTest(unittest.TestCase):
    """A changed setting acts on the device."""

    def setUp(self) -> None:
        self.screen = mock.create_autospec(Screen, instance=True)
        self.zone = mock.create_autospec(TimeZone, instance=True)
        self.effects = SettingsEffects(self.screen, self.zone)

    def acted(self) -> list[str]:
        return [name for name, _, _ in self.screen.method_calls + self.zone.method_calls]

    def test_apply(self) -> None:
        self.effects.apply(DEFAULTS, {**DEFAULTS, "interval_s": 30, "shuffle": False})
        self.assertEqual(self.acted(), [])
        self.effects.apply(DEFAULTS, {**DEFAULTS, "brightness": 40})
        self.assertEqual(self.acted(), ["follow_brightness"])
        self.effects.apply(DEFAULTS, {**DEFAULTS, "rotation": 90})
        self.assertEqual(self.acted(), ["follow_brightness"], "the display turns by itself")
        self.effects.apply(DEFAULTS, {**DEFAULTS, "time_zone": "Asia/Tokyo"})
        self.zone.apply.assert_called_once_with("Asia/Tokyo")


class DeviceTest(unittest.TestCase):
    """The description of the device is a JSON file. A malformed one is refused."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.content = json.loads((DEVICES / "odys-winpad-x9.json").read_text(encoding="utf-8"))

    def load(self, wanted: str | None, directory: Path = DEVICES) -> device.Device:
        values = {"ALUDRA_DEVICE": wanted} if wanted else {}
        with mock.patch.dict(os.environ, values):
            if wanted is None:
                os.environ.pop("ALUDRA_DEVICE", None)
            return device.load_device(directory)

    def test_bundled_description_loads(self) -> None:
        loaded = self.load(None)
        self.assertEqual((loaded.id, loaded.name), ("odys-winpad-x9", "Odys Winpad X9"))
        self.assertEqual((loaded.display.width_px, loaded.display.height_px), (800, 1280))
        self.assertEqual(loaded.display.default_rotation, 270)
        self.assertEqual((loaded.display.power_on, loaded.display.power_off), ("0", "4"))
        self.assertEqual(loaded.photos, device.PhotoSizes(1600, 640, 320))
        self.assertEqual(loaded.power_button.key_code, POWER_KEY)
        # axp20x-pek reports letting go. Held for a second the button asks.
        self.assertEqual(loaded.power_button.long_press_ms, 1000)
        self.assertTrue(loaded.power_button.reports_release)
        self.assertTrue(loaded.hardware_clock)
        # Measured on the device (system/clocks.py): below these floors it stutters.
        self.assertEqual(loaded.performance, device.Performance(1333000, 500))
        self.assertEqual(loaded, device.parse_device(self.content))
        for path in DEVICES.glob("*.json"):
            self.assertEqual(self.load(path.stem).id, path.stem, "the file is named after the id")

    def test_description_named_by_file(self) -> None:
        other = self.folder / "other.json"
        other.write_text(json.dumps({**self.content, "id": "other", "hardware_clock": False}))
        loaded = self.load(str(other))
        self.assertEqual((loaded.id, loaded.hardware_clock), ("other", False))
        self.assertEqual(self.load("other", self.folder), loaded)

    def test_unreadable_files(self) -> None:
        for name, text in (
            ("list", "[1, 2]"),
            ("cut", '{"id": "x"'),
            ("empty", ""),
            ("text", '"x"'),
        ):
            (self.folder / f"{name}.json").write_text(text)
            with self.assertRaises(DeviceError, msg=name):
                self.load(name, self.folder)
        with self.assertRaises(DeviceError):
            self.load("missing", self.folder)
        with self.assertRaises(DeviceError):
            self.load(str(self.folder / "missing.json"))

    def test_malformed_descriptions(self) -> None:
        display = self.content["display"]
        malformed = {
            "no id": {key: value for key, value in self.content.items() if key != "id"},
            "no battery": {key: value for key, value in self.content.items() if key != "battery"},
            "no section": {key: value for key, value in self.content.items() if key != "photos"},
            "section is no object": {**self.content, "power_button": 116},
            "section is a list": {**self.content, "photos": [1600, 640, 320]},
            "entry missing": {**self.content, "display": {"width_px": 800}},
            "unknown entry": {**self.content, "display": {**display, "colour": "red"}},
            "no rotation": {
                **self.content,
                "display": {k: v for k, v in display.items() if k != "default_rotation"},
            },
        }
        for value in (45, "90", 90.0, True):
            turned = {**display, "default_rotation": value}
            malformed[f"rotation {value!r}"] = {**self.content, "display": turned}
        button = self.content["power_button"]
        long_presses: tuple[object, ...] = (299, 5001, "1000", 1000.0, True, None)
        for held_ms in long_presses:
            held = {**button, "long_press_ms": held_ms}
            malformed[f"long press {held_ms!r}"] = {**self.content, "power_button": held}
        for said in (1, "true", None):
            released = {**button, "reports_release": said}
            malformed[f"release {said!r}"] = {**self.content, "power_button": released}
        no_release = {key: entry for key, entry in button.items() if key != "reports_release"}
        malformed["release not said"] = {**self.content, "power_button": no_release}
        floor_values: tuple[object, ...] = (0, -1, "500", 500.0, None)
        for floor in floor_values:
            floors = {"cpu_min_khz": 1333000, "gpu_min_mhz": floor}
            malformed[f"clock rate {floor!r}"] = {**self.content, "performance": floors}
        malformed["clock rate missing"] = {**self.content, "performance": {"gpu_min_mhz": 500}}
        for name, content in malformed.items():
            with self.assertRaises(DeviceError, msg=name):
                device.parse_device(content)
        plain = {key: value for key, value in self.content.items() if key != "performance"}
        self.assertIsNone(device.parse_device(plain).performance, "no floors: left alone")

    def test_service_takes_the_default_rotation_from_the_description(self) -> None:
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.folder)}):
            os.environ.pop("ALUDRA_DEVICE", None)
            app = App(Paths.from_environment())
        self.assertEqual(app.settings.core()["rotation"], 270)
        self.assertEqual(app.state.current()["device"]["rotation"], 270)

    def test_matches_are_sorted(self) -> None:
        for name in ("event10", "event2", "event1", "mouse0"):
            (self.folder / name).mkdir()
        found = [path.name for path in device.matches(str(self.folder / "event*"))]
        self.assertEqual(found, ["event1", "event10", "event2"])
        self.assertEqual(device.matches(str(self.folder / "none*")), [])
