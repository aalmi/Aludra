"""The data part of the countdown plugin: shape of `data`, setup, counting, order, the next run.

`SourceCase` gives every test a clock that stands still (25 November 2026, 10:46:40 in Berlin).
"""

from __future__ import annotations

import calendar
import datetime
import json
from pathlib import Path
from typing import Any
from unittest import mock

from plugins.countdown import source
from tests.lib.plugin_testing import SourceCase, run_in_starter

PLUGIN = Path(__file__).parent.parent
SETUP = {"setup": "events"}
ENTRY_KEYS = {"name", "state", "days", "date", "span", "anniversary", "mark", "next", "soon"}
MARK_KEYS = {"name", "unit", "value", "date", "in_days"}


def event(name: str, date: str, kind: str = "since", yearly: bool = False) -> dict[str, Any]:
    """Return one entry of the setting `events` as the service stores it."""
    return {"name": name, "date": date, "kind": kind, "yearly": yearly}


class CountdownCase(SourceCase):
    """Base: the settings of plugin.json. `on` moves the clock to noon of a day."""

    SOURCE = source
    SETTINGS = {"events": [], "milestones": True}  # noqa: RUF012 - read only

    def on(self, day: str) -> None:
        moment = datetime.datetime.combine(datetime.date.fromisoformat(day), datetime.time(12))
        self.now = int(moment.timestamp())

    def data(self, *events: dict[str, Any], **settings: Any) -> dict[str, Any]:
        data: dict[str, Any] = self.fetch(settings={"events": list(events), **settings})["data"]
        return data

    def entry(self, *events: dict[str, Any], **settings: Any) -> dict[str, Any]:
        first: dict[str, Any] = self.data(*events, **settings)["entries"][0]
        return first

    def counted(self, *events: dict[str, Any]) -> list[tuple[str, str, int]]:
        return [(e["name"], e["state"], e["days"]) for e in self.data(*events)["entries"]]


class Shape(CountdownCase):
    """`data` has exactly the fields of the README."""

    def test_complete_shape(self) -> None:
        result = self.fetch(settings={"events": [event("Mia", "2024-03-01", yearly=True)]})
        self.assertEqual(set(result), {"data", "next_s"})
        data = result["data"]
        self.assertEqual(set(data), {"today", "entries", "marks"})
        self.assertEqual(data["today"], "2026-11-25")
        thousand = {"unit": "days", "value": 1000, "date": "2026-11-26", "in_days": 1}
        expected = {
            "name": "Mia",
            "state": "since",
            "days": 999,
            "date": "2024-03-01",
            "span": {"years": 2, "months": 8, "days": 24, "weeks": 142},
            "anniversary": {"years": 3, "date": "2027-03-01", "in_days": 96},
            "mark": None,
            "next": thousand,
            "soon": True,
        }
        self.assertEqual(data["entries"], [expected])
        first = {"name": "Mia", **thousand}
        second = {"name": "Mia", "unit": "years", "value": 3, "date": "2027-03-01", "in_days": 96}
        self.assertEqual(data["marks"], [first, second])
        self.assertEqual(self.network.requests, [], "the plugin asks nobody")

    def test_examples_of_the_display_have_the_same_fields(self) -> None:
        files = sorted((PLUGIN / "tests/data").glob("*.json"))
        self.assertTrue(files, "the display has examples to compare")
        for file in files:
            example = json.loads(file.read_text(encoding="utf-8"))
            self.assertEqual(set(example), {"today", "entries", "marks"}, file.name)
            for entry in example["entries"]:
                self.assertEqual(set(entry), ENTRY_KEYS, file.name)
            for mark in example["marks"]:
                self.assertEqual(set(mark), MARK_KEYS, file.name)

    def test_an_empty_list_says_what_is_missing(self) -> None:
        self.assertEqual(self.fetch(), SETUP)
        for nothing in (None, "Mia", 5, {}, {"name": "Mia", "date": "2024-03-01"}):
            self.assertEqual(self.fetch(settings={"events": nothing}), SETUP)
        self.assertEqual(self.fetch(settings={"events": [event("Mia", "30.2.2024")]}), SETUP)
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        messages = description["messages"]
        self.assertEqual(
            set(messages["events"]),
            {"de", "en", "es", "it", "fr", "ar"},
            "the service shows the sentence",
        )


class Counting(CountdownCase):
    """How far away a day is, in which direction, and what the words of the display need."""

    def test_today_tomorrow_and_yesterday(self) -> None:
        urlaub = event("Urlaub", "2026-11-26", "until")
        self.assertEqual(self.counted(urlaub), [("Urlaub", "until", 1)])
        self.on("2026-11-26")
        self.assertEqual(self.counted(urlaub), [("Urlaub", "today", 0)])
        self.on("2026-11-27")
        self.assertEqual(self.counted(urlaub), [("Urlaub", "past", 1)])
        self.assertEqual(self.counted(event("Einzug", "2026-11-26")), [("Einzug", "since", 1)])

    def test_an_entry_that_counts_since_a_day_ahead_counts_down_until_it_begins(self) -> None:
        mia = event("Mia", "2026-12-01")
        self.assertEqual(self.entry(mia)["state"], "until")
        self.assertEqual((self.entry(mia)["days"], self.entry(mia)["span"]), (6, None))
        self.on("2026-12-01")
        born = self.entry(mia)
        self.assertEqual((born["state"], born["days"], born["span"]), ("today", 0, None))
        self.assertEqual(born["anniversary"]["date"], "2027-12-01")
        self.on("2026-12-02")
        span = {"years": 0, "months": 0, "days": 1, "weeks": 0}
        self.assertEqual((self.entry(mia)["state"], self.entry(mia)["span"]), ("since", span))

    def test_the_turn_of_the_year(self) -> None:
        self.on("2026-12-31")
        new_year = event("Neujahr", "2027-01-01", "until")
        self.assertEqual(self.counted(new_year), [("Neujahr", "until", 1)])
        entry = self.entry(event("Einzug", "2025-12-31"))
        self.assertEqual(entry["days"], 365)
        self.assertEqual(entry["span"], {"years": 1, "months": 0, "days": 0, "weeks": 52})
        self.assertEqual(entry["anniversary"], {"years": 2, "date": "2027-12-31", "in_days": 365})
        self.on("2027-01-01")
        self.assertEqual(self.entry(event("Einzug", "2025-12-31"))["span"]["days"], 1)

    def test_days_are_calendar_days_whatever_the_clock_does(self) -> None:
        # The night of 28 March 2027 has 23 hours, that of 31 October 2027 has 25.
        self.on("2027-03-27")
        self.assertEqual(self.entry(event("Ostern", "2027-03-29", "until"))["days"], 2)
        self.on("2027-11-01")
        self.assertEqual(self.entry(event("Einzug", "2027-10-30"))["days"], 2)
        self.now = calendar.timegm((2027, 3, 27, 22, 59, 59))  # 23:59:59 in Berlin
        self.assertEqual(self.data(event("x", "2027-03-27"))["today"], "2027-03-27")
        self.now += 1
        self.assertEqual(self.data(event("x", "2027-03-27"))["today"], "2027-03-28")

    def test_a_day_that_returns_every_year(self) -> None:
        birthday = event("Mias Geburtstag", "2024-03-01", "until", yearly=True)
        entry = self.entry(birthday)
        self.assertEqual(
            (entry["state"], entry["days"], entry["date"]), ("until", 96, "2027-03-01")
        )
        self.on("2027-03-01")
        self.assertEqual(self.counted(birthday), [("Mias Geburtstag", "today", 0)])
        self.on("2027-03-02")
        self.assertEqual(self.entry(birthday)["date"], "2028-03-01")
        wedding = event("Hochzeit", "2028-06-10", "until", yearly=True)
        self.assertEqual(self.entry(wedding)["date"], "2028-06-10", "its first time counts")
        once = event("Urlaub", "2024-03-01", "until")
        self.assertEqual(self.counted(once), [("Urlaub", "past", 1096)])

    def test_29_february_is_1_march_in_a_year_without_one(self) -> None:
        leap = event("Schalttag", "2024-02-29", yearly=True)
        self.assertEqual(self.entry(leap)["anniversary"]["date"], "2027-03-01")
        self.on("2027-02-28")
        entry = self.entry(leap)
        self.assertEqual(entry["span"], {"years": 2, "months": 11, "days": 30, "weeks": 156})
        self.assertIsNone(entry["mark"])
        self.on("2027-03-01")
        self.assertEqual(self.entry(leap)["mark"], {"unit": "years", "value": 3})
        self.on("2028-02-29")
        self.assertEqual(self.entry(leap)["mark"], {"unit": "years", "value": 4})
        self.on("2028-03-01")
        self.assertIsNone(self.entry(leap)["mark"])
        returning = event("Schalttag", "2024-02-29", "until", yearly=True)
        self.assertEqual(self.entry(returning)["date"], "2029-03-01")
        self.on("2027-06-01")
        self.assertEqual(self.entry(returning)["date"], "2028-02-29", "in its own year")


class Order(CountdownCase):
    """What is due today stands first, then what is soon, what comes, what is counted since."""

    EVENTS = (
        event("Einzug", "2019-08-01"),
        event("Vorbei", "2026-11-01", "until"),
        event("Urlaub", "2027-07-10", "until"),
        event("Mia", "2024-03-01"),
        event("Advent", "2026-11-29", "until"),
    )

    def names(self) -> list[str]:
        return [entry["name"] for entry in self.data(*self.EVENTS)["entries"]]

    def test_on_a_plain_day(self) -> None:
        self.on("2026-11-10")
        self.assertEqual(self.names(), ["Advent", "Urlaub", "Einzug", "Mia", "Vorbei"])
        self.assertFalse(any(entry["soon"] for entry in self.data(*self.EVENTS)["entries"]))

    def test_a_day_or_a_round_number_within_two_weeks_moves_up(self) -> None:
        self.on("2026-11-12")
        self.assertEqual(self.names()[:2], ["Mia", "Advent"], "1000 days in 14 days, not 17")
        self.on("2026-11-15")
        self.assertEqual(self.names()[:3], ["Mia", "Advent", "Urlaub"], "in 11 and in 14 days")
        self.on("2026-11-25")
        listed = self.data(*self.EVENTS)["entries"]
        self.assertEqual([entry["name"] for entry in listed[:2]], ["Mia", "Advent"])
        self.assertEqual([entry["soon"] for entry in listed], [True, True, False, False, False])
        self.assertEqual(listed[0]["next"]["in_days"], 1)
        self.assertIsNone(listed[2]["next"], "no reason to move up")
        self.assertIsNone(listed[4]["next"])

    def test_a_round_number_and_the_day_itself_stand_first(self) -> None:
        self.on("2026-11-26")
        self.assertEqual(self.names()[:2], ["Mia", "Advent"], "1000 days of Mia")
        self.on("2026-11-29")
        self.assertEqual(self.names(), ["Advent", "Urlaub", "Einzug", "Mia", "Vorbei"])
        self.assertEqual(self.data(*self.EVENTS)["entries"][0]["state"], "today")

    def test_marks_to_come_are_listed_nearest_first(self) -> None:
        marks = self.data(*self.EVENTS)["marks"]
        self.assertEqual([mark["in_days"] for mark in marks], sorted(m["in_days"] for m in marks))
        shown = [(mark["name"], mark["unit"], mark["value"]) for mark in marks]
        expected = [("Mia", "days", 1000), ("Einzug", "days", 3000)]
        self.assertEqual(shown[:2], expected)
        self.assertEqual(shown[2:], [("Mia", "years", 5), ("Einzug", "years", 10)])
        self.assertTrue(all(mark["in_days"] > 0 for mark in marks), "what is due today is no mark")


class Limits(CountdownCase):
    """Many entries, odd entries, and when the data part wants to run again."""

    def test_twenty_entries_and_no_more(self) -> None:
        many = [event(f"Tag {number}", f"2020-01-{number:02d}") for number in range(1, 26)]
        data = self.data(*many)
        self.assertEqual(len(data["entries"]), 20)
        self.assertEqual(data["entries"][19]["name"], "Tag 20", "the first twenty of the user")
        self.assertEqual(len(data["marks"]), 12)
        self.assertLess(len(json.dumps(data)), 8000)

    def test_nonsense_in_the_settings_is_left_out(self) -> None:
        odd: list[Any] = [
            None,
            "Mia",
            7,
            ["Mia", "2024-03-01"],
            {"name": "", "date": "2024-03-01"},
            {"name": "   ", "date": "2024-03-01"},
            {"name": 5, "date": "2024-03-01"},
            {"name": "Ohne Datum"},
            {"name": "x", "date": ""},
            {"name": "x", "date": "03-01"},
            {"name": "x", "date": "2025-02-29"},
            {"name": "x", "date": "2024-3-1"},
            {"name": "x", "date": "1899-12-31"},
            {"name": "x", "date": "2200-01-01"},
            {"name": "x", "date": 20240301},
        ]
        good = {"name": "  Mia  ", "date": "2024-03-01", "kind": "sideways", "yearly": "yes"}
        data = self.data(*odd, good, milestones="never")
        self.assertEqual([entry["name"] for entry in data["entries"]], ["Mia"])
        self.assertEqual(data["entries"][0]["state"], "since", "an unknown kind follows the date")
        units = [mark["unit"] for mark in data["marks"]]
        self.assertEqual(units, ["days", "years"], "only a clear no switches round numbers off")
        self.assertEqual(data["marks"][1]["value"], 5, "only a clear yes marks every year")
        long = self.entry({"name": "x" * 80, "date": "2024-03-01"})
        self.assertEqual(len(long["name"]), 30)

    def test_next_run_is_due_just_after_midnight_but_within_the_hour(self) -> None:
        mia = {"events": [event("Mia", "2024-03-01")]}
        self.assertEqual(self.fetch(settings=mia)["next_s"], 3600)
        self.now += 13 * 3600  # 23:46:40
        self.assertEqual(self.fetch(settings=mia)["next_s"], 13 * 60 + 20 + 5)
        self.now += 13 * 60 + 19  # one second before midnight
        self.assertEqual(self.fetch(settings=mia)["next_s"], 60, "never sooner than allowed")

    def test_midnight_is_the_one_of_the_calendar_when_the_clocks_change(self) -> None:
        mia = {"events": [event("Mia", "2024-03-01")]}
        with mock.patch.object(source, "LOOK_AGAIN_S", 10**6):
            self.now = calendar.timegm((2027, 3, 27, 23, 30, 0))  # 00:30 before a day of 23 hours
            self.assertEqual(self.fetch(settings=mia)["next_s"], 22 * 3600 + 1800 + 5)
            self.now = calendar.timegm((2026, 10, 24, 22, 30, 0))  # 00:30 before a day of 25 hours
            self.assertEqual(self.fetch(settings=mia)["next_s"], 24 * 3600 + 1800 + 5)


class InTheStarter(CountdownCase):
    """Once through the real starter of the service: own process, limits, no network."""

    def test_fetch_runs_as_the_service_runs_it(self) -> None:
        request = json.loads((PLUGIN / "tests/request.json").read_text(encoding="utf-8"))
        outcome = run_in_starter(PLUGIN, request)
        self.assertEqual(outcome.error, "")
        result = outcome.result or {}
        self.assertEqual(len(result["data"]["entries"]), len(request["settings"]["events"]))
        self.assertLessEqual(result["next_s"], 3600)
        self.assertEqual(run_in_starter(PLUGIN, {"settings": {}, "context": {}}).result, SETUP)

    def test_description_declares_what_the_data_part_reads(self) -> None:
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        events, milestones = description["settings"]
        self.assertEqual((events["key"], events["type"], events["max"]), ("events", "list", 20))
        fields = [(field["key"], field["type"]) for field in events["fields"]]
        expected = [("name", "text"), ("date", "date"), ("kind", "choice"), ("yearly", "switch")]
        self.assertEqual(fields, expected)
        kinds = [option["value"] for option in events["fields"][2]["options"]]
        self.assertEqual(kinds, ["since", "until"])
        self.assertEqual((milestones["key"], milestones["default"]), ("milestones", True))
        self.assertEqual(description["interval_s"], source.LOOK_AGAIN_S, "the hourly look")
        self.assertEqual((description["network"], description["uses"]), ([], ["attention"]))
