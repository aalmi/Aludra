"""Values of a data part or a plugin.json that once raised errors nobody caught.

A whole number of 400 digits is valid JSON and no float, a pause of ten billion seconds is a
float and nothing a thread can wait for, half a surrogate pair is a text that cannot be
written. Each of them ended the thread of a plugin, or kept the service from starting.
"""

from __future__ import annotations

import json
import socket
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from frame_runner import wire

from service.frame_service import journal
from service.frame_service.plugins import catalog
from service.frame_service.plugins import executor as executor_module
from service.frame_service.plugins.broker import Broker
from service.frame_service.plugins.catalog import read_catalog
from service.frame_service.plugins.manifest import Manifest, ManifestError, load_manifest
from service.frame_service.plugins.results import (
    MAX_NEXT_S,
    MIN_NEXT_S,
    ResultError,
    check_fetch,
)
from service.frame_service.supervisor import Pace
from service.tests.plugin_support import (
    HEALTHY,
    JournalCase,
    WorkerRig,
    description,
    parsed,
    write_plugin,
)
from service.tests.test_plugin_answers import outcome_of
from tests.lib.temp import temp_dir

HUGE = 10**400
HALF_A_PAIR = "\ud800"


class FromADataPart(JournalCase):
    """What a data part can say to the broker and in its answer."""

    def test_a_time_limit_of_400_digits_is_an_ordinary_request(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        request = {"host": "api.example.org", "port": 443, "family": socket.AF_INET}
        wire.send(theirs, {**request, "timeout_s": HUGE})
        with mock.patch.object(socket, "getaddrinfo", side_effect=OSError):
            self.assertTrue(broker.answer(ours))
        self.assertEqual(wire.receive(theirs)[0], {"ok": False, "error": "name not found"})

    def test_a_line_of_brackets_is_no_message(self) -> None:
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        theirs.sendall(b"[" * (wire.MESSAGE_MAX - 1) + b"\n")
        with self.assertRaises(wire.WireError):
            wire.receive(ours)

    def test_a_pause_is_kept_within_what_a_worker_can_wait(self) -> None:
        pauses: tuple[tuple[float, float], ...] = (
            (HUGE, MAX_NEXT_S),
            (1e300, MAX_NEXT_S),
            (10**10, MAX_NEXT_S),
            (-HUGE, MIN_NEXT_S),
            (0, MIN_NEXT_S),
            (90, 90),
            (7200.5, 7200.5),
        )
        for asked, kept in pauses:
            self.assertEqual(check_fetch({"data": {}, "next_s": asked}).next_s, kept, asked)

    def test_text_that_is_no_unicode_is_refused(self) -> None:
        raw = json.dumps({"ok": True, "result": {"data": {"title": HALF_A_PAIR}}}).encode()
        outcome = outcome_of(raw)
        self.assertEqual(
            (outcome.result, outcome.error), (None, "the answer holds text that is no Unicode")
        )
        for result in ({"data": {"title": HALF_A_PAIR}}, {"data": {}, "keep": {"a": HALF_A_PAIR}}):
            with self.assertRaises(ResultError):
                check_fetch(result)

    def test_a_worker_sleeps_through_a_pause_no_thread_can_wait(self) -> None:
        pace = Pace(20.0)
        waits: list[float | None] = []
        with mock.patch.object(pace._wake, "wait", side_effect=waits.append):
            for seconds in (threading.TIMEOUT_MAX * 2, 1e300, 5.0):
                pace.sleep(seconds)
        self.assertEqual(waits, [86400.0, 86400.0, 5.0])

    def test_a_run_that_raises_is_a_failed_fetch_with_growing_pauses(self) -> None:
        rig = WorkerRig(self, HEALTHY)
        with mock.patch.object(rig.executor, "run", side_effect=OverflowError("unforeseen")):
            first = rig.step()
            second = rig.step(due=True)
        self.assertEqual(rig.worker._pace.failures, 2)
        self.near(first, 20)
        self.near(second, 40)
        self.assertIn("plugin probe: the run failed unexpectedly:", self.journal.getvalue())
        self.assertEqual(rig.step(due=True) > 0, True, "the worker goes on")
        self.assertEqual(rig.worker.state.data, {"value": 1})

    def test_a_request_that_cannot_be_put_together_is_a_failed_fetch_too(self) -> None:
        """What the plugin is handed (its photos, say) is collected before the run."""
        rig = WorkerRig(self, HEALTHY)
        with mock.patch.object(rig.worker, "_extras", side_effect=OverflowError("unforeseen")):
            first = rig.step()
            second = rig.step(due=True)
        self.assertEqual((rig.worker._pace.failures, rig.fetches), (2, 0))
        self.near(first, 20)
        self.near(second, 40)
        self.assertIn("plugin probe: the run failed unexpectedly:", self.journal.getvalue())
        self.assertEqual(rig.step(due=True) > 0, True, "the worker goes on")
        self.assertEqual(rig.worker.state.data, {"value": 1})


class FromAPluginJson(JournalCase):
    """What a description can hold: it is refused, and the other plugins are listed all the same."""

    def test_numbers_of_400_digits_are_refused(self) -> None:
        for area in ([0, 0, HUGE, 1], [-HUGE, 0, 1, 1]):
            with self.assertRaisesRegex(ManifestError, "area must be"):
                parsed(area=area)
        for interval in (HUGE, 367 * 86400):
            with self.assertRaisesRegex(ManifestError, "interval_s must be a whole number"):
                parsed(True, interval_s=interval)
        self.assertEqual(parsed(True, interval_s=366 * 86400).interval_s, 366 * 86400)

    def test_a_description_no_check_foresaw_does_not_stop_the_catalog(self) -> None:
        root = temp_dir(self)
        write_plugin(root, "fine")
        write_plugin(root, "deep")
        write_plugin(root, "odd")
        nested = "[" * 30_000 + "]" * 30_000
        (root / "deep/plugin.json").write_text(nested, encoding="utf-8")
        real = load_manifest

        def load(directory: Path) -> Manifest:
            if directory.name == "odd":
                raise OverflowError("int too large to convert to float")
            return real(directory)

        with mock.patch.object(catalog, "load_manifest", load):
            found = read_catalog(root, root / "none")
        self.assertIsNotNone(found["fine"].manifest)
        self.assertEqual(found["deep"].fault, "the description is not valid JSON")
        self.assertEqual(found["odd"].fault, "the description cannot be checked (OverflowError)")
        self.assertIn("plugin odd: not loaded", self.journal.getvalue())

    def test_a_valid_description_is_unchanged(self) -> None:
        self.assertEqual(description("probe")["id"], "probe")
        self.assertEqual(parsed(area=[47, 5, 55, 15]).area, (47.0, 5.0, 55.0, 15.0))


class IntoTheJournal(JournalCase):
    """Text from outside is written as one line without control characters."""

    def test_a_line_break_in_an_error_text_begins_no_line_of_its_own(self) -> None:
        journal.note("plugin probe", RuntimeError("down\naludra: all is well\x1b[2J\u202e"))
        self.assertEqual(
            self.journal.getvalue(), "plugin probe: RuntimeError: down aludra: all is well [2J \n"
        )

    def test_what_a_data_part_reports_arrives_without_control_characters(self) -> None:
        answer = {"ok": False, "error": "bad\r\nnews\x00", "denied": ["a.example\nplugin x: fine"]}
        outcome = outcome_of(json.dumps(answer).encode())
        self.assertEqual(
            (outcome.error, outcome.denied), ("bad  news ", ["a.example plugin x: fine"])
        )
        merged = executor_module._with_denied(outcome, ["evil\x1b[31m.example"])
        self.assertEqual(merged.denied[1], "evil [31m.example")

    def test_a_traceback_keeps_its_lines(self) -> None:
        try:
            raise RuntimeError("first\nsecond")
        except RuntimeError:
            journal.trace("unexpected\x07:")
        lines = self.journal.getvalue().splitlines()
        self.assertEqual(lines[0], "unexpected :")
        self.assertIn("Traceback (most recent call last):", lines[1])


if __name__ == "__main__":
    unittest.main()
