"""Foreign files: text that steers, broken and cut off parts, files that cost too much."""

from __future__ import annotations

import time
import unittest
from typing import Any

from plugins.appointments import events, lines
from plugins.appointments.effort import Effort, TooMuchError
from plugins.appointments.tests.samples import ZONE, event, file
from plugins.appointments.tests.test_events import SPAN, EventCase


class ContentTest(EventCase):
    """Foreign text: escapes, folds, signs that steer, broken parts."""

    def titles(self, *parts: str) -> list[Any]:
        return [found["title"] for found in self.read(*parts).events]

    def test_escapes_and_folded_letters(self) -> None:
        self.assertEqual(
            self.titles(event(":20261224", title="Essen\\, Oma\\; Opa\\nund \\\\ mehr")),
            ["Essen, Oma; Opa und \\ mehr"],
        )
        whole = file(event(":20261224", title="Müller"))
        cut = whole.index("ü".encode()) + 1
        calendar = lines.parse(whole[:cut] + b"\r\n " + whole[cut:])
        self.assertEqual(
            events.read(calendar, SPAN).events[0]["title"], "Müller", "cut inside a letter"
        )

    def test_a_title_is_one_line_without_hidden_signs(self) -> None:
        self.assertEqual(
            self.titles(event(":20261224", title="a\u202eb\u200bc\td\u2028e")), ["abc d e"]
        )
        self.assertEqual(
            self.titles(event(":20261224", title="x" * 500)), ["x" * events.TITLE_LENGTH]
        )
        self.assertEqual(self.titles(event(":20261224", title="  ")), [None])
        self.assertEqual(
            self.titles(event(":20261224", title="\U0001f468\u200d\U0001f469")),
            ["\U0001f468\u200d\U0001f469"],
        )
        persian = "\u0645\u06cc\u200c\u0631\u0648\u0645"
        self.assertEqual(self.titles(event(":20261224", title=persian)), [persian])

    def test_only_what_is_shown_goes_on(self) -> None:
        found = self.read(
            event(
                ":20261224",
                "DESCRIPTION:geheim",
                "ATTENDEE:mailto:oma@example.org",
                "LOCATION:Praxis",
            )
        ).events[0]
        self.assertEqual(set(found), {"title", "place", "starts", "ends", "first_day", "last_day"})
        self.assertEqual(found["place"], "Praxis")

    def test_a_broken_event_does_not_take_the_others_along(self) -> None:
        for broken in (
            ":",
            ":20261345",
            ":morgen",
            ";TZID=Nowhere/Land:20261224T100000",
            ":99991231T235959Z",
            ":00010101T000000",
        ):
            named = event(":20261224", "RECURRENCE-ID" + broken, uid="c", title="Kaputt")
            shown = [
                one["title"] for one in self.read(named, event(":20261224", title="Gut")).events
            ]
            self.assertIn("Gut", shown, broken)
            found = self.read(
                event(broken, uid="b", title="Kaputt"), event(":20261224", title="Gut")
            )
            self.assertEqual([one["title"] for one in found.events], ["Gut"], broken)
        found = self.read(
            event(";VALUE=DATE:20261224", "DURATION:P99999D", "RRULE:FREQ=DAILY"),
            event(":20261224", uid="b", title="Gut"),
        )
        self.assertIn("Gut", [one["title"] for one in found.events])

    def test_an_unreadable_event_of_long_ago_is_no_loss(self) -> None:
        for start, partly in (("20100101T100000", False), ("20261224T100000", True)):
            found = self.read(event(";TZID=Nowhere/Land:" + start))
            self.assertEqual((found.events, found.partly), ([], partly))

    def test_a_broken_zone_costs_its_own_events_only(self) -> None:
        broken = ZONE.replace("16010101", "00010101").replace(
            "RRULE:", "RRULE:UNTIL=99991231T235959Z;"
        )
        found = self.read(
            broken.replace("TZOFFSETFROM:+0200", "TZOFFSETFROM:+1200"),
            event(";TZID=W. Europe Standard Time:20261224T100000", uid="b", title="Kaputt"),
            event(":20261224", title="Gut"),
        )
        self.assertIn("Gut", [one["title"] for one in found.events])

    def test_a_zone_whose_name_needs_escapes(self) -> None:
        name = "(UTC+01:00) Amsterdam, Berlin"
        for written in (name.replace(",", "\\,"), name):
            zone = ZONE.replace("W. Europe Standard Time", written)
            found = self.shown(zone, event(f';TZID="{name}":20261224T100000'))
            self.assertEqual(found, ["2026-12-24 10:00-10:00 Termin"])

    def test_several_calendars_in_one_file(self) -> None:
        document = file(event(":20261224", title="Eins")) + file(
            event(":20261225", uid="b", title="Zwei")
        )
        found = events.read(lines.parse(document), SPAN).events
        self.assertEqual([one["title"] for one in found], ["Eins", "Zwei"])

    def test_what_stands_after_the_end_is_ignored(self) -> None:
        document = file(event(":20261224")) + b"END:VCALENDAR\r\nX\r\n"
        self.assertEqual(len(events.read(lines.parse(document), SPAN).events), 1)

    def test_a_file_that_was_cut_off_is_not_taken_for_whole(self) -> None:
        whole = file(event(":20261224"))
        for end in (whole.index(b"SUMMARY"), whole.index(b"END:VCALENDAR")):
            with self.assertRaises(lines.CutOffError):
                lines.parse(whole[:end])

    def test_what_costs_too_much_ends(self) -> None:
        endless = [
            event(f":20000101T{n % 24:02}0000Z", "RRULE:FREQ=DAILY;COUNT=100000", uid=str(n))
            for n in range(600)
        ]
        names = ",".join(f"{n}{day}" for n in range(1, 54) for day in ("MO", "TU", "WE", "TH"))
        never = f"RRULE:FREQ=YEARLY;BYDAY={names};BYMONTH=2;BYMONTHDAY=30"
        started = time.monotonic()
        with self.assertRaises(TooMuchError):
            events.read(lines.parse(file(event(":20260101", never))), SPAN, Effort(0.02))
        with self.assertRaises(TooMuchError):
            events.read(lines.parse(file(*endless)), SPAN, Effort(0.3))
        self.assertLess(time.monotonic() - started, 2)
        with self.assertRaises(TooMuchError):
            lines.parse(b"BEGIN:VCALENDAR\n" + b"UID:\n" * (lines.KEPT_MAX + 1))
        crowd = "RDATE:" + ",".join(
            f"20261224T{n // 3600:02}{n // 60 % 60:02}{n % 60:02}" for n in range(6000)
        )
        with self.assertRaises(TooMuchError):
            self.read(event(":20261224T000000", crowd))

    def test_what_is_not_needed_is_not_kept(self) -> None:
        part = lines.parse(file(event(":20261224", "DESCRIPTION:geheim", "ATTENDEE;CN=Oma:x")))
        names = {line.name for line in part.components[0].properties}
        self.assertEqual(names, {"UID", "SUMMARY", "DTSTART"})

    def test_an_alarm_inside_an_event_is_not_the_event(self) -> None:
        alarm = "\n".join(["BEGIN:VALARM", "SUMMARY:Wecker", "TRIGGER:-PT15M", "END:VALARM"])
        self.assertEqual(self.titles(event(":20261224", alarm)), ["Termin"])

    def test_what_is_no_calendar(self) -> None:
        for text in (
            b"",
            b"<!DOCTYPE html><html></html>",
            b"BEGIN:VCARD\nEND:VCARD\n",
            b"BEGIN:VCALENDAR\nEND:VEVENT\n",
            b"\xff\xfe\x00",
        ):
            with self.assertRaises(lines.NotACalendarError, msg=repr(text)):
                lines.parse(text)
        self.assertEqual(lines.parse(b"\xef\xbb\xbfBEGIN:VCALENDAR\nEND:VCALENDAR").components, [])

    def test_many_years_are_read_quickly(self) -> None:
        many = [
            event(f":{2000 + n % 26}{n % 12 + 1:02}{n % 28 + 1:02}T100000Z", uid=str(n))
            for n in range(8000)
        ]
        birthdays = [
            event(f":19{n % 90 + 10}0{n % 9 + 1}15", "RRULE:FREQ=YEARLY", uid=f"b{n}")
            for n in range(300)
        ]
        document = file(*many, *birthdays)
        started = time.process_time()
        events.read(lines.parse(document), SPAN)
        self.assertLess(time.process_time() - started, 5)
        print(f"{len(document)} bytes in {time.process_time() - started:.2f} s")


if __name__ == "__main__":
    unittest.main()
