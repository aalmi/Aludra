"""Appointments as calendar programs write them: zones, repetitions, exceptions, broken lines."""

from __future__ import annotations

import datetime
import os
import time
import unittest
from typing import Any
from unittest import mock

from plugins.appointments import events, lines, moments, zones
from plugins.appointments.effort import Effort
from plugins.appointments.tests.samples import ZONE, event, file

FIRST = datetime.date(2026, 12, 23)
SPAN = events.Span(FIRST, FIRST + datetime.timedelta(days=30))
BERLIN = ";TZID=Europe/Berlin:"


class EventCase(unittest.TestCase):
    """The frame stands in Berlin."""

    def setUp(self) -> None:
        """Set the zone of the frame."""
        patcher = mock.patch.dict(os.environ, {"TZ": "Europe/Berlin"})
        patcher.start()
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(patcher.stop)

    def read(self, *parts: str, span: events.Span = SPAN) -> events.Found:
        return events.read(lines.parse(file(*parts)), span)

    def shown(self, *parts: str, span: events.Span = SPAN) -> list[str]:
        """Return the appointments as `day time title` in the time of the frame."""
        return [self.line(found) for found in self.read(*parts, span=span).events]

    @staticmethod
    def line(found: dict[str, Any]) -> str:
        if found["starts"] is None:
            days = {found["first_day"], found["last_day"]}
            return f"{'/'.join(sorted(days))} {found['title']}"
        begin, end = (datetime.datetime.fromtimestamp(found[key]) for key in ("starts", "ends"))
        return f"{begin:%Y-%m-%d %H:%M}-{end:%H:%M} {found['title']}"


class TimeTest(EventCase):
    """When an event takes place."""

    def test_the_ways_to_write_a_moment(self) -> None:
        cases = {
            BERLIN + "20261224T180000": "18:00",
            ":20261224T170000Z": "18:00",
            ":20261224T180000": "18:00",
            ";TZID=America/New_York:20261224T120000": "18:00",
            ";TZID=/freeassociation.sourceforge.net/Europe/Berlin:20261224T180000": "18:00",
            ';TZID="Europe/Berlin":20261224T180000': "18:00",
            ";TZID=W. Europe Standard Time:20261224T180000": "18:00",
        }
        for start, expected in cases.items():
            with self.subTest(start):
                found = self.shown(ZONE, event(start, "DURATION:PT1H30M"))
                self.assertEqual(found, [f"2026-12-24 {expected}-19:30 Termin"])

    def test_a_described_zone_knows_summer_and_winter(self) -> None:
        """What Outlook describes agrees with the real zone, at the changes as well."""
        calendar = lines.parse(file(ZONE))
        own = zones.described(calendar, FIRST, Effort())["W. Europe Standard Time"]
        real = zones.zone("Europe/Berlin", {})
        self.assertIsNotNone(real)
        for moment in (
            "2026-01-15 12:00", "2026-03-29 01:59", "2026-03-29 03:00", "2026-07-01 00:00",
            "2026-10-25 01:59", "2026-10-25 03:00", "2027-08-01 09:00", "1999-07-01 09:00",
        ):  # fmt: skip
            wall = datetime.datetime.fromisoformat(moment)
            seconds = [moments.Moment(wall, zone).seconds() for zone in (own, real)]
            self.assertEqual(seconds[0], seconds[1], moment)

    def test_a_weekly_event_keeps_its_time_across_the_change_to_summer_time(self) -> None:
        span = events.Span(datetime.date(2027, 3, 20), datetime.date(2027, 4, 5))
        found = self.shown(
            event(BERLIN + "20260105T190000", "DURATION:PT1H", "RRULE:FREQ=WEEKLY"), span=span
        )
        self.assertEqual(
            found, [f"2027-{day} 19:00-20:00 Termin" for day in ("03-22", "03-29", "04-05")]
        )

    def test_an_event_far_away_falls_on_the_day_of_the_frame(self) -> None:
        start = ";TZID=Asia/Tokyo:20261225T020000"
        self.assertEqual(
            self.shown(event(start, "DURATION:PT1H")), ["2026-12-24 18:00-19:00 Termin"]
        )

    def test_whole_days_end_before_the_day_of_their_end(self) -> None:
        day = ";VALUE=DATE:"
        self.assertEqual(
            self.shown(event(day + "20261224", "DTEND;VALUE=DATE:20261225")), ["2026-12-24 Termin"]
        )
        self.assertEqual(
            self.shown(event(day + "20261224")), ["2026-12-24 Termin"], "without an end"
        )
        self.assertEqual(
            self.shown(event(day + "20261220", "DTEND;VALUE=DATE:20261227")),
            ["2026-12-20/2026-12-26 Termin"],
        )
        self.assertEqual(
            self.shown(event(day + "20261220", "DTEND;VALUE=DATE:20261223")), [], "over yesterday"
        )

    def test_an_event_until_midnight_does_not_reach_the_next_day(self) -> None:
        found = self.read(
            event(BERLIN + "20261224T200000", "DTEND" + BERLIN + "20261225T000000")
        ).events[0]
        self.assertEqual((found["first_day"], found["last_day"]), ("2026-12-24", "2026-12-24"))
        over = self.read(
            event(BERLIN + "20261222T200000", "DTEND" + BERLIN + "20261223T010000")
        ).events[0]
        self.assertEqual((over["first_day"], over["last_day"]), ("2026-12-22", "2026-12-23"))

    def test_an_end_before_the_start_counts_as_none(self) -> None:
        found = self.shown(event(BERLIN + "20261224T180000", "DTEND" + BERLIN + "20261224T170000"))
        self.assertEqual(found, ["2026-12-24 18:00-18:00 Termin"])


class RepetitionTest(EventCase):
    """Rules together with their exceptions."""

    WEEKLY = (
        BERLIN + "20261201T170000",
        "DURATION:PT1H",
        "RRULE:FREQ=WEEKLY;UNTIL=20270105T160000Z",
    )

    def days(self, *more: str, others: tuple[str, ...] = ()) -> list[str]:
        start, *rest = self.WEEKLY
        return [line[5:16] for line in self.shown(event(start, *rest, *more), *others)]

    def test_the_end_of_a_rule_still_counts(self) -> None:
        self.assertEqual(self.days(), ["12-29 17:00", "01-05 17:00"])

    def test_the_end_of_a_rule_as_a_day(self) -> None:
        found = self.shown(event(BERLIN + "20261201T170000", "RRULE:FREQ=WEEKLY;UNTIL=20261229"))
        self.assertEqual([line[5:10] for line in found], ["12-29"])

    def test_days_taken_out(self) -> None:
        for line in (
            "EXDATE" + BERLIN + "20261229T170000", "EXDATE:20261229T160000Z",
            "EXDATE;VALUE=DATE:20261229", "EXDATE" + BERLIN + "20261222T170000,20261229T170000",
        ):  # fmt: skip
            self.assertEqual(self.days(line), ["01-05 17:00"], line)

    def test_whole_days_taken_out(self) -> None:
        rule = "RRULE:FREQ=DAILY;COUNT=4"
        for line in ("EXDATE;VALUE=DATE:20261225", "EXDATE:20261225T000000"):
            found = self.shown(event(";VALUE=DATE:20261224", rule, line))
            self.assertEqual([one[5:10] for one in found], ["12-24", "12-26", "12-27"], line)

    def test_a_moved_occurrence_stands_at_its_new_time_only(self) -> None:
        moved = event(
            BERLIN + "20261230T090000",
            "DURATION:PT1H",
            "RECURRENCE-ID" + BERLIN + "20261229T170000",
            title="Verlegt",
        )
        self.assertEqual(self.days(others=(moved,)), ["12-30 09:00", "01-05 17:00"])

    def test_an_occurrence_moved_into_the_span_and_out_of_it(self) -> None:
        inside = event(BERLIN + "20261224T090000", "RECURRENCE-ID" + BERLIN + "20261215T170000")
        outside = event(BERLIN + "20270601T090000", "RECURRENCE-ID" + BERLIN + "20261229T170000")
        self.assertEqual(self.days(others=(inside, outside)), ["12-24 09:00", "01-05 17:00"])

    def test_a_cancelled_occurrence_and_a_cancelled_event(self) -> None:
        gone = event(
            BERLIN + "20261229T170000",
            "RECURRENCE-ID" + BERLIN + "20261229T170000",
            "STATUS:CANCELLED",
        )
        self.assertEqual(self.days(others=(gone,)), ["01-05 17:00"])
        self.assertEqual(self.days("STATUS:CANCELLED"), [])
        moved = event(BERLIN + "20261230T090000", "RECURRENCE-ID" + BERLIN + "20261229T170000")
        self.assertEqual(self.days("STATUS:CANCELLED", others=(moved,)), [])

    def test_the_later_version_of_an_event_counts(self) -> None:
        old = event(BERLIN + "20261224T100000", "SEQUENCE:1", title="Alt")
        new = event(BERLIN + "20261224T110000", "SEQUENCE:2", title="Neu")
        for order in ((old, new), (new, old)):
            self.assertEqual([line[17:] for line in self.shown(*order)], ["11:00 Neu"])

    def test_extra_days(self) -> None:
        found = self.days("RDATE" + BERLIN + "20261226T100000,20261229T170000")
        self.assertEqual(
            found, ["12-26 10:00", "12-29 17:00", "01-05 17:00"], "one named twice stands once"
        )
        period = event(
            BERLIN + "20261224T080000",
            "RDATE;VALUE=PERIOD:20261226T100000Z/PT2H,20261227T100000Z/20261227T103000Z",
        )
        self.assertEqual(
            [line[5:22] for line in self.shown(period)],
            ["12-24 08:00-08:00", "12-26 11:00-13:00", "12-27 11:00-11:30"],
        )

    def test_a_birthday_of_long_ago(self) -> None:
        found = self.shown(event(";VALUE=DATE:19540102", "RRULE:FREQ=YEARLY", title="Oma"))
        self.assertEqual(found, ["2027-01-02 Oma"])

    def test_a_long_event_that_began_before_the_span(self) -> None:
        found = self.shown(
            event(";VALUE=DATE:20250101", "DURATION:P2W", "RRULE:FREQ=MONTHLY;BYMONTHDAY=15")
        )
        self.assertEqual(found, ["2026-12-15/2026-12-28 Termin", "2027-01-15/2027-01-28 Termin"])

    def test_a_rule_that_is_not_followed_shows_what_is_certain_and_says_so(self) -> None:
        found = self.read(event(BERLIN + "20261224T100000", "RRULE:FREQ=YEARLY;BYWEEKNO=52"))
        self.assertEqual((len(found.events), found.partly), (1, True))
        self.assertFalse(self.read(event(BERLIN + "20261224T100000")).partly)
        found = self.read(event(BERLIN + "20261224T100000", "EXRULE:FREQ=DAILY"))
        self.assertTrue(found.partly, "an old way to take days out")

    def test_a_day_taken_out_that_nobody_can_read_costs_nothing_else(self) -> None:
        for line, partly in (
            ("EXDATE:", False),
            ("EXDATE:20261224T100000,", False),
            ("EXDATE;TZID=Nowhere/Land:20261224T100000", True),
        ):
            found = self.read(event(BERLIN + "20261224T100000", "RRULE:FREQ=DAILY;COUNT=3", line))
            self.assertGreaterEqual(len(found.events), 2, line)
            self.assertEqual(found.partly, partly, line)

    def test_a_changed_occurrence_named_in_the_other_way(self) -> None:
        for start, name in (
            (BERLIN + "20261224T100000", "RECURRENCE-ID;VALUE=DATE:20261225"),
            (";VALUE=DATE:20261224", "RECURRENCE-ID:20261225T000000"),
            (";VALUE=DATE:20261224", "RECURRENCE-ID:20261225T000000Z"),
            (";VALUE=DATE:20261224", "RECURRENCE-ID:20261224T230000Z"),
        ):
            series = event(start, "RRULE:FREQ=DAILY;COUNT=3")
            moved = event(BERLIN + "20270102T100000", name, title="Verlegt")
            shown = self.shown(series, moved)
            self.assertEqual([one[5:10] for one in shown], ["12-24", "12-26", "01-02"], name)

    def test_what_changes_from_a_day_on_is_left_out_and_said(self) -> None:
        series = event(BERLIN + "20261224T100000", "RRULE:FREQ=DAILY")
        name = "RECURRENCE-ID;RANGE=THISANDFUTURE" + BERLIN + "20261226T100000"
        changed = event(BERLIN + "20261226T150000", name, title="Neu")
        found = self.read(series, changed)
        self.assertEqual([one["first_day"][8:] for one in found.events], ["24", "25", "26"])
        self.assertEqual((found.events[-1]["title"], found.partly), ("Neu", True))
        evening = event(";TZID=America/New_York:20261224T200000", "RRULE:FREQ=DAILY")
        changed = event(":20270105T100000Z", "RECURRENCE-ID;RANGE=THISANDFUTURE:20261227T010000Z")
        days = [one["first_day"][5:] for one in self.read(evening, changed).events]
        self.assertEqual(days, ["12-25", "12-26", "01-05"], "the id names the evening of the 26th")


if __name__ == "__main__":
    unittest.main()
