"""The data part of the calendar plugin: several calendars, failures, secrets, the entry check."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from typing import Any
from unittest import mock

from plugins.appointments import calendars, events, source
from plugins.appointments.effort import RUN_S, TooMuchError
from plugins.appointments.lines import KEPT_MAX
from plugins.appointments.tests.samples import event, file
from tests.lib.plugin_testing import SourceCase, run_in_starter

PLUGIN = Path(__file__).parent.parent
TOKEN = "private-4711"  # noqa: S105 - invented, the secret this test follows
HOME = f"https://cal.example.org/{TOKEN}/basic.ics"
WORK = f"https://work.example.net/{TOKEN}.ics"
EVENT_KEYS = {"title", "place", "starts", "ends", "first_day", "last_day", "calendar"}
CALENDAR_KEYS = {"id", "name", "colour", "state", "as_of", "partly"}
DAY_S = 86400


def entry(address: str = HOME, name: str = "Familie", colour: str = "blue") -> dict[str, Any]:
    """Return one entry of the setting `calendars` as the service stores it."""
    return {"address": address, "name": name, "colour": colour}


def dentist() -> str:
    """Return an appointment of today, 15:00 to 16:00 in Berlin."""
    return event(":20261125T140000Z", "DURATION:PT1H", "LOCATION:Praxis", title="Zahnarzt")


class CalendarCase(SourceCase):
    """Two calendars: the family's and the one of work."""

    SOURCE = source
    BOTH = (entry(), entry(WORK, "Arbeit", "orange"))

    def setUp(self) -> None:
        """Answer both addresses."""
        super().setUp()
        workshop = event(":20261125T080000Z", "DURATION:PT4H", title="Workshop")
        self.network.answers[HOME] = file(dentist())
        self.network.answers[WORK] = file(workshop)
        self.printed = ""

    def ask(self, *entries: dict[str, Any], **more: Any) -> dict[str, Any]:
        """Fetch the calendars and note what the data part printed."""
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            answer = self.fetch(settings={"calendars": list(entries or self.BOTH)}, **more)
        self.printed = printed.getvalue()
        return answer

    @staticmethod
    def titles(answer: dict[str, Any]) -> list[str]:
        return [found["title"] for found in answer["data"]["events"]]

    @staticmethod
    def states(answer: dict[str, Any]) -> list[str]:
        return [found["state"] for found in answer["data"]["calendars"]]


class FetchTest(CalendarCase):
    """What comes of calendars that answer, and of ones that do not."""

    def test_shape(self) -> None:
        answer = self.ask()
        self.assertEqual(set(answer), {"data"})
        self.assertEqual(set(answer["data"]), {"calendars", "events", "cut"})
        self.assertEqual([set(one) for one in answer["data"]["events"]], [EVENT_KEYS] * 2)
        self.assertEqual([set(one) for one in answer["data"]["calendars"]], [CALENDAR_KEYS] * 2)
        self.assertEqual(answer["data"]["calendars"][1]["colour"], "orange")
        self.assertEqual(self.titles(answer), ["Workshop", "Zahnarzt"])
        self.assertEqual([one["calendar"] for one in answer["data"]["events"]], [1, 0])

    def test_without_a_calendar_it_asks_for_one(self) -> None:
        self.assertEqual(self.fetch(settings={"calendars": []}), {"setup": "calendars"})
        unusable = [None, "x", {}, entry("http://cal.example.org/a"), entry("kept:0123")]
        self.assertEqual(self.fetch(settings={"calendars": unusable}), {"setup": "calendars"})
        self.assertEqual(self.network.requests, [])

    def test_the_order_whole_days_first_and_what_has_begun_before_them(self) -> None:
        self.network.answers[HOME] = file(
            event(":20261125T100000Z", title="Mittag", uid="1"),
            event(";VALUE=DATE:20261125", title="Geburtstag", uid="2"),
            event(";VALUE=DATE:20261120", "DTEND;VALUE=DATE:20261128", title="Ferien", uid="3"),
            event(";VALUE=DATE:20261124", title="Gestern", uid="4"),
            event(";VALUE=DATE:20261126", title="Morgen", uid="5"),
        )
        shown = self.titles(self.ask(entry()))
        self.assertEqual(shown, ["Ferien", "Geburtstag", "Mittag", "Morgen"])

    def test_one_calendar_that_fails_keeps_what_it_had(self) -> None:
        before = self.later(self.ask()["data"], 1800)
        self.network.answers[WORK] = 503
        answer = self.ask(previous=before)
        self.assertEqual(self.titles(answer), ["Workshop", "Zahnarzt"])
        self.assertEqual((self.states(answer), answer["incomplete"]), (["ok", "stale"], True))
        ages = [one["as_of"] for one in answer["data"]["calendars"]]
        self.assertEqual(ages[0] - ages[1], 1800, "each says how old it is")
        again = self.ask(previous=self.later(answer["data"], 1800))
        self.assertEqual(self.titles(again), ["Workshop", "Zahnarzt"], "also the second time")

    def test_what_is_over_is_not_kept(self) -> None:
        before = self.later(self.ask()["data"], DAY_S)
        self.network.answers[WORK] = 503
        self.assertEqual(self.titles(self.ask(previous=before)), [])

    def test_if_none_answers_the_run_fails_and_the_service_keeps_the_last(self) -> None:
        before = self.ask()["data"]
        self.network.answers.clear()
        with self.assertRaises(RuntimeError):
            self.ask(previous=before)

    def test_an_address_that_is_withdrawn_is_named_and_not_tried_at_once(self) -> None:
        for gone in (404, 403, b"<!doctype html><p>Sign in</p>"):
            self.network.answers[WORK] = gone
            answer = self.ask()
            self.assertEqual(self.states(answer), ["ok", "denied"])
            self.assertNotIn("incomplete", answer)
        self.assertEqual(self.states(self.ask(entry(WORK))), ["denied"])

    def test_a_calendar_that_cannot_be_read_takes_no_other_along(self) -> None:
        before = self.ask()["data"]
        for error in (OverflowError(TOKEN), RecursionError(TOKEN), TooMuchError(TOKEN)):
            real = events.read
            broken = [error, None]

            def read(*given: Any, trouble: list[Any] = broken, real: Any = real) -> Any:
                if trouble and (one := trouble.pop(0)) is not None:
                    raise one
                return real(*given)

            with mock.patch.object(events, "read", read):
                answer = self.ask(entry(WORK, "Arbeit"), entry(), previous=before)
            self.assertEqual(self.states(answer), ["unreadable", "ok"])
            self.assertEqual(self.titles(answer), ["Workshop", "Zahnarzt"], "what it had stays")
            self.assertNotIn(TOKEN, json.dumps(answer) + self.printed)

    def test_a_file_that_was_cut_off_is_asked_for_again(self) -> None:
        self.network.answers[WORK] = file(dentist())[:-20]
        answer = self.ask()
        self.assertEqual((self.states(answer), answer["incomplete"]), (["ok", "stale"], True))

    def test_a_removed_calendar_leaves_nothing_behind(self) -> None:
        before = self.ask()["data"]
        self.network.answers[HOME] = 503
        self.network.answers["https://third.example.org/"] = file()
        third = entry("https://third.example.org/c.ics")
        answer = self.ask(third, entry(), previous=before)
        self.assertEqual(self.titles(answer), ["Zahnarzt"], "the one of work is gone")
        self.assertEqual(answer["data"]["events"][0]["calendar"], 1, "it follows its calendar")

    def test_whatever_came_before_does_no_harm(self) -> None:
        broken: dict[str, Any] = {"calendars": [{}], "events": [{}]}
        others: list[Any] = [None, [], {}, {"calendars": 3, "events": []}, broken]
        for before in others:
            self.assertEqual(self.titles(self.ask(previous=before)), ["Workshop", "Zahnarzt"])

    def test_the_limit_is_said(self) -> None:
        many = [event(f":202612{n % 20 + 1:02}T{n % 24:02}0000Z", uid=str(n)) for n in range(300)]
        self.network.answers[HOME] = file(*many)
        self.assertFalse(self.ask(entry(WORK))["data"]["cut"])
        data = self.ask()["data"]
        self.assertEqual((len(data["events"]), data["cut"]), (source.EVENTS_MAX, True))

    def test_the_time_is_shared_between_the_calendars(self) -> None:
        entries = [entry(f"https://cal{n}.example.org/a.ics") for n in range(7)]
        self.network.answers["https://"] = file(dentist())
        self.ask(*entries)
        self.assertEqual(len(self.network.requests), calendars.CALENDARS_MAX)
        self.assertLess(self.network.options[0][1], RUN_S * source.FETCHING_PART / 5 + 0.1)

    def test_the_address_stays_a_secret(self) -> None:
        self.network.answers[WORK] = 503
        answer = self.ask()
        self.assertNotIn(TOKEN, json.dumps(answer) + self.printed)
        self.assertIn("could not be read", self.printed)
        self.network.answers.clear()
        with self.assertRaises(RuntimeError) as caught:
            self.ask()
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_in_the_starter_of_the_service(self) -> None:
        outcome = run_in_starter(PLUGIN, {"settings": {"calendars": []}, "context": {}})
        self.assertEqual(outcome.result, {"setup": "calendars"})


class CheckTest(CalendarCase):
    """The trial before a calendar is stored."""

    def check(self, **changes: Any) -> dict[str, Any]:
        request = self.request(key="calendars", entry={**entry(name=""), **changes})
        answer: dict[str, Any] = source.check(request)
        return answer

    def test_the_name_of_the_calendar_where_none_was_typed(self) -> None:
        self.assertEqual(self.check(), {"entry": entry(name="Familie")})
        self.assertEqual(self.check(name="Wir")["entry"]["name"], "Wir")
        self.network.answers[HOME] = file(name="Eine sehr lange Bezeichnung <b>ohne Ende")
        name = self.check()["entry"]["name"]
        self.assertLessEqual(len(name), calendars.NAME_LENGTH)
        self.assertNotIn("<", name, "the setting refuses these signs")
        self.network.answers[HOME] = b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n"
        self.assertEqual(self.check()["entry"]["name"], "cal.example.org")

    def test_why_it_is_refused(self) -> None:
        big = b"BEGIN:VCALENDAR\r\n" + b"X" * calendars.LIMIT_BYTES
        cases = (
            (404, "denied"),
            (b"\xef\xbb\xbf\n <!DOCTYPE html><html></html>", "web_page"),
            (b"BEGIN:VCARD\r\nEND:VCARD\r\n", "no_calendar"),
            (big, "too_large"),
            (file(dentist())[:-20], "unreadable"),
            (b"BEGIN:VCALENDAR\r\n" + b"UID:\r\n" * (KEPT_MAX + 1), "unreadable"),
        )
        for answer, reason in cases:
            self.network.answers[HOME] = answer
            self.assertEqual(self.check(), {"refused": reason})
        self.network.answers.clear()
        self.assertEqual(self.check(), {"refused": "unreachable"})

    def test_every_reason_has_its_sentence(self) -> None:
        described = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        reasons = {"not_allowed", "too_large", "unreachable", "redirected", "denied"}
        reasons |= {"no_calendar", "web_page", "unreadable", source.SETUP_CALENDARS}
        self.assertEqual(set(described["messages"]), reasons)

    def test_the_colours_are_those_of_the_description(self) -> None:
        described = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        fields = {field["key"]: field for field in described["settings"][0]["fields"]}
        options = tuple(option["value"] for option in fields["colour"]["options"])
        self.assertEqual(options, calendars.COLOURS)
