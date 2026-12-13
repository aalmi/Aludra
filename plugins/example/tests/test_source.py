"""The data part of the example plugin: shape of `data`, setup, the calendar, the search.

`SourceCase` gives every test a clock that stands still (25 November 2026, 10:46:40 in Berlin),
a network that reaches nobody and a folder for files.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

from plugins.example import days, source
from tests.lib.plugin_testing import SourceCase, run_in_starter

PLUGIN = Path(__file__).parent.parent
CHRISTMAS_EVE = {"value": "christmas_eve", "label": "Heiligabend"}
DATA_TYPES: dict[str, type] = {
    "today": str,
    "day_of_year": int,
    "days_in_year": int,
    "chosen": dict,
    "upcoming": list,
    "computed": int,
}


class ExampleCase(SourceCase):
    """Base: the settings of plugin.json with a day chosen, German as the language."""

    SOURCE = source
    SETTINGS = {  # noqa: RUF012 - read only
        "title": "",
        "day": CHRISTMAS_EVE,
        "own": [],
        "rows": 5,
        "weekday": True,
        "unit": "days",
    }
    CONTEXT = {"language": "de"}  # noqa: RUF012 - read only

    def data(self, **settings: Any) -> dict[str, Any]:
        data: dict[str, Any] = self.fetch(settings=settings)["data"]
        return data


class Shape(ExampleCase):
    """`data` has exactly the fields and types of the README."""

    def test_complete_shape(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data", "next_s"})
        data = result["data"]
        self.assertEqual({key: type(value) for key, value in data.items()}, DATA_TYPES)
        self.assertEqual((data["today"], data["computed"]), ("2026-11-25", self.now))
        self.assertEqual((data["day_of_year"], data["days_in_year"]), (329, 365))
        chosen = {"id": "christmas_eve", "name": "Heiligabend", "date": "2026-12-24", "days": 29}
        self.assertEqual(data["chosen"], chosen)
        self.assertEqual(len(json.dumps(data)) < 2000, True)

    def test_example_of_the_display_has_the_same_fields(self) -> None:
        example = json.loads((PLUGIN / "tests/data/example.json").read_text(encoding="utf-8"))
        self.assertEqual(set(example), set(DATA_TYPES))
        self.assertEqual(set(example["chosen"]), set(self.data()["chosen"]))

    def test_without_a_day_the_plugin_says_what_is_missing(self) -> None:
        sentence = {"setup": "day"}
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(
            set(description["messages"]["day"]),
            {"de", "en", "es", "it", "fr", "ar"},
            "the service shows it",
        )
        for missing in (None, {}, {"value": "birthday", "label": "x"}, {"value": 5}, "easter"):
            self.assertEqual(self.fetch(settings={"day": missing}), sentence)
        self.assertEqual(self.network.requests, [], "the plugin asks nobody")


class Calendar(ExampleCase):
    """Which days follow, how far away they are, and when the plugin wants to run again."""

    def test_upcoming_days_come_nearest_first_and_as_many_as_asked_for(self) -> None:
        names = [day["name"] for day in self.data()["upcoming"]]
        self.assertEqual(names, ["Nikolaus", "Heiligabend", "Silvester", "Neujahr", "Valentinstag"])
        self.assertEqual([day["days"] for day in self.data()["upcoming"]], [11, 29, 36, 37, 81])
        for rows, count in ((1, 1), (8, 8), (99, 8), (0, 1), ("many", 5), (True, 5), (2.9, 2)):
            self.assertEqual(len(self.data(rows=rows)["upcoming"]), count, rows)

    def test_the_day_itself_counts_as_zero_and_then_it_is_next_years(self) -> None:
        self.now += 29 * 86400
        self.assertEqual(self.data()["chosen"]["days"], 0)
        self.now += 86400
        chosen = self.data()["chosen"]
        self.assertEqual((chosen["date"], chosen["days"]), ("2027-12-24", 364))

    def test_easter_moves(self) -> None:
        known = {2025: (4, 20), 2026: (4, 5), 2027: (3, 28), 2038: (4, 25), 2000: (4, 23)}
        for year, (month, day) in known.items():
            self.assertEqual(days.easter_sunday(year), datetime.date(year, month, day))
        easter = self.data(day={"value": "easter", "label": "x"})["chosen"]
        self.assertEqual((easter["date"], easter["days"]), ("2027-03-28", 123))

    def test_leap_year_has_a_day_more(self) -> None:
        self.now += 2 * 365 * 86400  # 24 November 2028
        data = self.data()
        self.assertEqual((data["today"], data["days_in_year"]), ("2028-11-24", 366))

    def test_next_run_is_due_just_after_midnight(self) -> None:
        self.now += 12 * 3600 + 43 * 60 + 20  # half past eleven in the evening
        self.assertEqual(self.fetch()["next_s"], 30 * 60 + 5)
        self.now += 30 * 60 - 1  # one second before midnight
        self.assertEqual(self.fetch()["next_s"], 60, "never sooner than the service allows")

    def test_looks_again_within_an_hour_in_case_the_date_is_corrected(self) -> None:
        self.assertEqual(self.fetch()["next_s"], 3600, "not 13 hours until midnight")

    def test_names_follow_the_language_of_the_frame(self) -> None:
        english = self.fetch(context={"language": "en"})["data"]
        self.assertEqual(english["chosen"]["name"], "Christmas Eve")
        french = self.fetch(context={"language": "fr"})["data"]
        self.assertEqual(french["chosen"]["name"], "Réveillon de Noël")
        other = self.fetch(context={"language": "xx"})["data"]
        self.assertEqual(
            other["chosen"]["name"], "Christmas Eve", "English where a name is missing"
        )


class OwnDays(ExampleCase):
    """The days of the user (setting `own`, a list) join the days to come."""

    def upcoming(self, own: Any) -> list[tuple[str, str, int]]:
        listed = self.data(own=own, rows=8)["upcoming"]
        return [(day["name"], day["date"], day["days"]) for day in listed]

    def test_own_days_stand_among_the_others_by_distance(self) -> None:
        own = [{"name": "Oma", "date": "12-01"}, {"name": " Hochzeitstag ", "date": "11-25"}]
        first = self.upcoming(own)[:3]
        expected = [("Hochzeitstag", "2026-11-25", 0), ("Oma", "2026-12-01", 6)]
        self.assertEqual(first, [*expected, ("Nikolaus", "2026-12-06", 11)])
        ids = [day["id"] for day in self.data(own=own)["upcoming"][:2]]
        self.assertEqual(ids, ["own_1", "own_0"], "an own day is known by its place in the list")

    def test_a_day_that_has_passed_is_next_years_and_29_february_waits_for_its_year(self) -> None:
        own = [{"name": "Gestern", "date": "11-24"}, {"name": "Schalttag", "date": "02-29"}]
        listed = days.own_days(own, datetime.date(2026, 11, 25))
        self.assertEqual([day["date"] for day in listed], ["2027-11-24", "2028-02-29"])
        self.assertEqual([day["days"] for day in listed], [364, 461])

    def test_entries_that_are_no_day_are_left_out(self) -> None:
        good = {"name": "Oma", "date": "12-01"}
        odd: list[Any] = [
            {"name": "", "date": "12-01"},
            {"name": "x", "date": "13-01"},
            {"name": "x"},
        ]
        odd += [{"name": 5, "date": "12-01"}, {"name": "x", "date": "2026-12-01"}, "Oma", None]
        self.assertEqual(self.upcoming([*odd, good])[0][0], "Oma")
        self.assertEqual(len(days.own_days([*odd, good], datetime.date(2026, 11, 25))), 1)
        for nothing in (None, "Oma", {"name": "Oma"}, 5):
            self.assertEqual(self.upcoming(nothing)[0][0], "Nikolaus")
        long = days.own_days([{"name": "x" * 40, "date": "12-01"}], datetime.date(2026, 11, 25))
        self.assertEqual(len(long[0]["name"]), 24)

    def test_description_declares_the_list_the_data_part_reads(self) -> None:
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        setting = next(entry for entry in description["settings"] if entry["key"] == "own")
        self.assertEqual([field["key"] for field in setting["fields"]], ["name", "date"])
        self.assertEqual((setting["type"], setting["fields"][1].get("year")), ("list", False))


class Search(ExampleCase):
    """The search of the setting `day` offers the known days."""

    def labels(self, query: str, **more: Any) -> list[str]:
        return [hit["label"] for hit in self.search("day", query, **more)["results"]]

    def test_every_word_of_the_query_has_to_be_in_the_name(self) -> None:
        self.assertEqual(self.labels("ni"), ["Nikolaus"])
        self.assertEqual(self.labels("TAG"), ["Ostersonntag", "Tag der Arbeit", "Valentinstag"])
        self.assertEqual(self.labels("tag arbeit"), ["Tag der Arbeit"])
        self.assertEqual(self.labels("xyz"), [])
        self.assertEqual(len(self.labels("")), 8)

    def test_results_carry_the_id_and_fit_the_pattern_of_the_setting(self) -> None:
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        setting = next(entry for entry in description["settings"] if entry["key"] == "day")
        hits = self.search("day", "")["results"]
        self.assertEqual({hit["value"] for hit in hits}, set(days.NAMES))
        for hit in hits:
            self.assertRegex(hit["value"], f"^(?:{setting['pattern']})$")

    def test_language_and_other_settings(self) -> None:
        self.assertEqual(self.labels("eve", context={"language": "en"})[0], "Christmas Eve")
        # A language the plugin brings no names in gets the English ones, a strange one too.
        self.assertEqual(self.labels("eve", context={"language": "xx"})[0], "Christmas Eve")
        self.assertEqual(self.labels("eve", context={"language": "../x"})[0], "Christmas Eve")
        with self.assertRaises(ValueError):
            self.search("unit", "x")


class InTheStarter(ExampleCase):
    """Once through the real starter of the service: own process, limits, no network."""

    def test_fetch_and_search_run_as_the_service_runs_them(self) -> None:
        request = {"settings": self.SETTINGS, "context": self.CONTEXT}
        outcome = run_in_starter(PLUGIN, request)
        self.assertEqual(outcome.error, "")
        self.assertEqual((outcome.result or {})["data"]["chosen"]["id"], "christmas_eve")
        found = run_in_starter(PLUGIN, {**request, "key": "day", "query": "sil"}, "search")
        self.assertEqual(
            (found.result or {})["results"], [{"value": "new_years_eve", "label": "Silvester"}]
        )
