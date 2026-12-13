"""Stopping the service from outside (SIGTERM), also in its first seconds (`app.main`)."""

from __future__ import annotations

import os
import signal
import unittest
from typing import Any
from unittest import mock

from service.frame_service import app as service_app
from service.frame_service import legacy_import
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir


class StartingService:
    """Stands in for `App`: notes what `main` calls, and is stopped while it starts or serves."""

    def __init__(self, *stopped_in: str) -> None:
        self.calls: list[str] = []
        self._stopped_in = stopped_in
        self.boot_record = self.plugins = self.places = self.window = self

    def _step(self, name: str) -> None:
        self.calls.append(name)
        if name in self._stopped_in:
            os.kill(os.getpid(), signal.SIGTERM)  # handled before the next line runs

    def start(self) -> None:
        self._step("start")

    def serve(self) -> None:
        self._step("serve")

    def note_stopped(self) -> None:
        self.calls.append("end noted")

    def stop(self) -> None:
        self._step("plugins stopped")

    def close(self) -> None:
        self.calls.append("places written")

    def close_now(self) -> None:
        self.calls.append("window closed")


class StopTest(unittest.TestCase):
    """A stop ends the service through its tidying up, whenever it comes."""

    def setUp(self) -> None:
        # Without a handler of the service, the signal must not end the test run: it is noted.
        self.unhandled: list[int] = []
        before = signal.signal(signal.SIGTERM, lambda number, _frame: self.unhandled.append(number))
        self.addCleanup(signal.signal, signal.SIGTERM, before)

    def stopped(self, *moments: str) -> list[str]:
        service = StartingService(*moments)

        def build(_paths: Any) -> StartingService:
            return service

        with mock.patch.object(service_app, "App", build), self.assertRaises(SystemExit) as end:
            service_app.main()
        self.assertEqual(end.exception.code, 0)
        self.assertEqual(self.unhandled, [], "the service handles the stop itself")
        return service.calls

    def test_a_stop_while_the_service_starts(self) -> None:
        tidied = ["end noted", "plugins stopped", "places written", "window closed"]
        self.assertEqual(self.stopped("start"), ["start", *tidied])

    def test_a_stop_while_the_service_answers(self) -> None:
        tidied = ["end noted", "plugins stopped", "places written", "window closed"]
        self.assertEqual(self.stopped("serve"), ["start", "serve", *tidied])

    def test_a_second_stop_while_tidying_up_changes_nothing(self) -> None:
        # systemd may repeat the signal: only the first one ends the service, the tidying up
        # runs to its end all the same (the write window is closed).
        calls = self.stopped("serve", "plugins stopped")
        self.assertEqual(calls[-3:], ["plugins stopped", "places written", "window closed"])


class StopWhileBuildingTest(unittest.TestCase):
    """A stop while the parts are built (the import of an older version writes then)."""

    def setUp(self) -> None:
        before = signal.signal(signal.SIGTERM, signal.SIG_DFL)
        self.addCleanup(signal.signal, signal.SIGTERM, before)

    def test_the_write_window_is_closed(self) -> None:
        windows: list[WriteWindow] = []

        def stopped_import(_paths: Any, window: WriteWindow) -> list[str]:
            windows.append(window)
            window.__enter__()  # the import is in the middle of a write
            os.kill(os.getpid(), signal.SIGTERM)  # handled before the next line runs
            return []

        environment = mock.patch.dict(os.environ, {"ALUDRA_TEST": str(temp_dir(self))})
        importing = mock.patch.object(legacy_import, "run_at_start", stopped_import)
        closing = mock.patch.object(WriteWindow, "close_now", autospec=True)
        with environment, importing, closing as closed, self.assertRaises(SystemExit) as end:
            service_app.main()
        self.assertEqual(end.exception.code, 0)
        self.assertEqual([call.args[0] for call in closed.call_args_list], windows)
        self.assertEqual(len(windows), 1)


if __name__ == "__main__":
    unittest.main()
