"""The boot record: at every start one line on how the run before ended (system/boot_record.py)."""

from __future__ import annotations

import json
import time
import unittest
from typing import Any
from unittest import mock

from service.frame_service import files
from service.frame_service.system import boot_record
from service.frame_service.system.boot_record import BootRecord, Start
from service.frame_service.system.status import Battery
from service.frame_service.write_window import WriteWindow
from service.tests.api_support import ApiCase
from tests.lib.temp import temp_dir

BOOT, OTHER_BOOT = "boot-one", "boot-two"


class CountingWindow(WriteWindow):
    """A write window of a writable system that counts how often it was entered."""

    def __init__(self) -> None:
        super().__init__(False)
        self.entered = 0

    def __enter__(self) -> CountingWindow:
        """Count the entry and enter."""
        self.entered += 1
        super().__enter__()
        return self


class Device:
    """What a run of the service sees: its data area, the boot id, the battery, the clocks."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.data = temp_dir(test)
        self.window = CountingWindow()
        self.boot = BOOT
        self.battery: Battery | None = Battery(80, False)
        self.now = 1_795_000_000.0
        self.monotonic = 100.0

    def run(self) -> BootRecord:
        """Start a run of the service: it records its start."""
        record = BootRecord(
            self.data,
            self.window,
            lambda: self.battery,
            boot_id=lambda: self.boot,
            clock=lambda: self.now,
            monotonic=lambda: self.monotonic,
        )
        self.now += 60
        record.record_start()
        return record

    def lines(self) -> list[dict[str, Any]]:
        text = (self.data / boot_record.STARTS_FILE).read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines()]


class BootRecordTest(unittest.TestCase):
    """Each way a run can end, as the next start tells it."""

    def setUp(self) -> None:
        self.device = Device(self)

    def next_start(self) -> Start:
        """Start the next run and return its line (after a restart of the device by default)."""
        self.device.boot = OTHER_BOOT if self.device.boot == BOOT else BOOT
        start = self.device.run().last_start
        assert start is not None  # noqa: S101 - set by record_start
        return start

    def test_first_start_knows_no_run_before(self) -> None:
        start = self.device.run().last_start
        self.assertEqual(start.previous_end if start else None, boot_record.FIRST)
        self.assertEqual(self.device.lines()[0]["battery"], 80)

    def test_each_end_the_service_asks_for_is_told(self) -> None:
        for end in (boot_record.RESTART_SETTINGS, boot_record.SHUTDOWN_SETTINGS):
            record = self.device.run()
            self.device.now += 30
            record.note_end(end)
            ended_at = int(self.device.now)
            start = self.next_start()
            self.assertEqual((start.previous_end, start.previous_end_at), (end, ended_at))

    def test_shutdown_after_holding_the_power_button_is_told_as_such(self) -> None:
        record = self.device.run()
        record.note_power_question()
        self.device.monotonic += 20
        record.note_shutdown()
        self.assertEqual(self.next_start().previous_end, boot_record.SHUTDOWN_POWER_BUTTON)
        record = self.device.run()
        record.note_power_question()
        self.device.monotonic += boot_record.POWER_QUESTION_S + 1
        record.note_shutdown()
        self.assertEqual(self.next_start().previous_end, boot_record.SHUTDOWN_SETTINGS)
        self.device.run().note_shutdown()
        self.assertEqual(self.next_start().previous_end, boot_record.SHUTDOWN_SETTINGS)

    def test_stop_from_outside_keeps_an_end_asked_for_before(self) -> None:
        record = self.device.run()
        record.note_end(boot_record.RESTART_SETTINGS)
        record.note_stopped()
        self.assertEqual(self.next_start().previous_end, boot_record.RESTART_SETTINGS)
        self.device.run().note_stopped()
        self.assertEqual(self.next_start().previous_end, boot_record.STOPPED)

    def test_only_the_run_itself_writes_its_end(self) -> None:
        # The update from the card that marked a run's end from outside is gone: a marker this
        # run did not write does not keep it from writing its own.
        record = self.device.run()
        run = self.device.lines()[-1]["run"]
        boot_record.write_end(self.device.data, run, boot_record.RESTART_UPDATE, 1)
        record.note_stopped()
        self.assertEqual(self.next_start().previous_end, boot_record.STOPPED)

    def test_without_an_end_the_run_ended_unexpectedly(self) -> None:
        self.device.run()
        start = self.next_start()
        self.assertEqual((start.previous_end, start.previous_end_at), ("unexpected", None))
        self.device.run()  # the same boot: only the service ended
        self.assertEqual(self.device.lines()[-1]["previous_end"], boot_record.CRASHED)

    def test_marker_of_an_older_run_is_not_this_end(self) -> None:
        self.device.run().note_end(boot_record.RESTART_SETTINGS)
        self.next_start()
        self.assertEqual(self.next_start().previous_end, boot_record.UNEXPECTED)

    def test_an_announced_battery_shutdown_is_noted_once(self) -> None:
        record = self.device.run()
        record.note_battery_low()
        record.note_battery_low()
        self.assertEqual(self.device.window.entered, 2, "the start, then written once")
        self.assertEqual(self.next_start().previous_end, boot_record.BATTERY_EMPTY)

    def test_an_end_in_order_after_a_low_battery_is_that_end(self) -> None:
        record = self.device.run()
        record.note_battery_low()
        record.note_stopped()
        self.assertEqual(self.next_start().previous_end, boot_record.STOPPED)

    def test_after_an_end_in_order_a_low_battery_is_not_noted(self) -> None:
        record = self.device.run()
        record.note_end(boot_record.RESTART_SETTINGS)
        record.note_battery_low()
        self.assertEqual(self.next_start().previous_end, boot_record.RESTART_SETTINGS)

    def test_switched_off_for_the_empty_battery_stays_that_end(self) -> None:
        record = self.device.run()
        record.note_battery_low()
        record.note_battery_shutdown()
        record.note_stopped()  # systemd stops the service on the way down
        self.assertEqual(self.next_start().previous_end, boot_record.BATTERY_EMPTY)
        record = self.device.run()
        record.note_battery_shutdown()
        record.note_end(boot_record.RESTART_SETTINGS)  # asked for during the last minute
        self.assertEqual(self.next_start().previous_end, boot_record.RESTART_SETTINGS)

    def test_the_start_names_the_charge_or_none_without_a_battery(self) -> None:
        self.device.battery = Battery(64, False)
        self.device.run()
        self.device.battery = None
        self.device.run()
        self.assertEqual([line["battery"] for line in self.device.lines()], [64, None])

    def test_one_write_per_start_and_the_file_keeps_the_last_fifty(self) -> None:
        writes = mock.patch.object(files, "write_atomic", wraps=files.write_atomic)
        with writes as counted:
            for _ in range(boot_record.KEPT_STARTS + 10):
                self.device.run()
        self.assertEqual(counted.call_count, boot_record.KEPT_STARTS + 10)
        self.assertEqual(self.device.window.entered, boot_record.KEPT_STARTS + 10)
        lines = self.device.lines()
        self.assertEqual(len(lines), boot_record.KEPT_STARTS)
        self.assertEqual(lines[-1]["at"], int(self.device.now), "the newest is last")

    def test_a_line_cut_by_a_power_loss_is_left_out(self) -> None:
        self.device.run()
        with (self.device.data / boot_record.STARTS_FILE).open("a", encoding="utf-8") as file:
            file.write('{"run": "cut')
        start = self.next_start()
        self.assertEqual(start.previous_end, boot_record.UNEXPECTED)
        self.assertEqual(len(self.device.lines()), 2)

    def test_a_failing_write_is_reported_and_the_start_still_known(self) -> None:
        with mock.patch.object(files, "write_atomic", side_effect=OSError("full")):
            record = self.device.run()
            record.note_end(boot_record.RESTART_SETTINGS)
        self.assertIsNotNone(record.last_start)
        self.assertFalse((self.device.data / boot_record.STARTS_FILE).exists())


class ThroughTheServiceTest(ApiCase):
    """The running service records its start, says so in the state and marks a restart."""

    def test_start_is_in_the_state_and_a_restart_is_marked(self) -> None:
        data = self.stack.data_dir / "data"
        last_start = self.state()["device"]["last_start"]
        self.assertEqual(last_start["previous_end"], boot_record.FIRST)
        self.assertIsNone(last_start["previous_end_at"])
        self.assertAlmostEqual(last_start["at"], time.time(), delta=120)
        (line,) = boot_record.read_starts(data)
        self.assertEqual(line.at, last_start["at"])
        self.assertEqual(self.post("/api/v2/device", {"action": "restart"})[0], 200)
        marker = boot_record.read_end(data)
        self.assertEqual((marker["run"], marker["end"]), (line.run, boot_record.RESTART_SETTINGS))
