"""The date of a caption is YYYY-MM-DD on every Python (photos/calendar_day.py).

From Python 3.11 on date.fromisoformat also reads "20240101" and week dates. The device runs
3.13, the tests also run on 3.9, where these forms fail anyway. Found by the tests in trixie.
"""

from __future__ import annotations

import datetime
import unittest

from service.frame_service.photos.calendar_day import calendar_day
from service.frame_service.photos.uploads import clean_caption

OTHER_FORMS = ("20240101", "2024-W01-1", "2024W011", "2024-001", "2024-01-01T00:00")


class CalendarDayTest(unittest.TestCase):
    """Only a real day in the one written form is a date."""

    def test_the_one_form(self) -> None:
        self.assertEqual(calendar_day("2024-02-29"), datetime.date(2024, 2, 29))

    def test_other_forms_and_types(self) -> None:
        for text in (*OTHER_FORMS, " 2024-01-01", "2024-02-30", "", 20240101, None, [""]):
            self.assertIsNone(calendar_day(text), text)

    def test_captions_refuse_the_other_forms(self) -> None:
        for text in OTHER_FORMS:
            self.assertEqual(clean_caption("Ort", text), ("Ort", ""), text)
        self.assertEqual(clean_caption(" Ort ", " 2024-01-01 "), ("Ort", "2024-01-01"))
