"""How long the starts took until the first photo (start_duration.py)."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest import mock

from service.frame_service.api_v2 import routes
from service.frame_service.system import start_duration, start_logo
from service.frame_service.system.start_duration import StartDuration
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir


class StartDurationTest(unittest.TestCase):
    """One write per boot, the last five, read back by the start logo."""

    def setUp(self) -> None:
        self.data = temp_dir(self)
        self.since_boot = 19.04

    def note(self) -> StartDuration:
        noted = StartDuration(self.data, WriteWindow(active=False), lambda: self.since_boot)
        with redirect_stdout(io.StringIO()):
            noted.note_photo_shown()
            noted.note_photo_shown()  # the second photo of the same start changes nothing
        return noted

    def test_first_photo_ends_the_start(self) -> None:
        self.note()
        self.assertEqual(start_duration.read(self.data), [19.0])
        self.assertEqual(start_logo.expected_s(self.data), 19.0)

    def test_the_last_five(self) -> None:
        for since_boot in (10, 11, 12, 13, 14, 15, 16):
            self.since_boot = since_boot
            self.note()
        self.assertEqual(start_duration.read(self.data), [12, 13, 14, 15, 16])
        self.assertEqual(start_logo.expected_s(self.data), 14)

    def test_a_late_first_photo_is_no_start_of_the_device(self) -> None:
        self.since_boot = start_duration.LATEST_S + 1  # the display or the service restarted
        self.note()
        self.assertFalse((self.data / start_duration.FILE).exists())

    def test_damaged_file(self) -> None:
        (self.data / start_duration.FILE).write_text("{")
        self.note()
        content = json.loads((self.data / start_duration.FILE).read_text())
        self.assertEqual(content, {"ready_s": [19.0]})


class DisplayReportTest(unittest.TestCase):
    """The display's report of a photo it shows ends the start. Other reports do not."""

    def report(self, body: dict[str, object], found: bool = True) -> int:
        """Return how often the report noted the end of the start."""
        request = mock.MagicMock()
        request.app.photos.library.find.return_value = object() if found else None
        routes.post_display(request, body)
        return int(request.app.start_duration.note_photo_shown.call_count)

    def test_reports(self) -> None:
        self.assertEqual(self.report({"photo": "a1"}), 1)
        self.assertEqual(self.report({"photo": None}), 0)
        self.assertEqual(self.report({"photo": "gone"}, found=False), 0)
        self.assertEqual(self.report({"detail": None}), 0)
