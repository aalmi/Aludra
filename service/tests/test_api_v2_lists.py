"""Tests of the setting types `date` and `list` over HTTP: describing, changing, refusing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from service.tests.api_support import ApiCase
from service.tests.plugin_support import write_plugin
from tests.lib.stack import ServiceStack

FIELDS: list[dict[str, Any]] = [
    {"key": "name", "type": "text", "label": {"de": "Name"}, "pattern": "[^<>]{1,30}"},
    {"key": "day", "type": "date", "year": False, "hint": {"de": "Jedes Jahr."}},
    {"key": "kind", "type": "choice", "options": ["birthday", "other"]},
]
SETTINGS: list[dict[str, Any]] = [
    {"key": "start", "type": "date"},
    {"key": "events", "type": "list", "max": 2, "item": "{name} · {day}", "fields": FIELDS},
    {"key": "names", "type": "list", "max": 40, "fields": [{"key": "name", "type": "text"}]},
]
OMA = {"name": "Oma", "day": "02-29", "kind": "birthday"}
OPA = {"name": "Opa", "day": "", "kind": "other"}
PATH = "/api/v2/plugins/dates"


def _add_plugin(data_dir: Path) -> None:
    write_plugin(data_dir / "data/plugins", "dates", settings=SETTINGS)


class DateAndListRouteTest(ApiCase):
    """A plugin of the user with a date and two lists, reached like any other."""

    @classmethod
    def setUpClass(cls) -> None:
        """Start the service with the plugin `dates` among the plugins of the user."""
        cls.stack = ServiceStack(environment=cls.environment, prepare=_add_plugin)
        cls.addClassCleanup(cls._stop)
        cls.client = cls.stack.client

    def chosen(self) -> dict[str, Any]:
        found: dict[str, Any] = self.plugin("dates")["settings"]
        return found

    def test_description_names_year_fields_item_and_max(self) -> None:
        status, described, _ = self.get(f"{PATH}/describe")
        self.assertEqual(status, 200)
        start, events, names = described["settings"]
        self.assertEqual((start["year"], start["fields"], start["item"]), (True, None, None))
        self.assertEqual((start["default"], start["max"]), ("", None))
        self.assertEqual(
            (events["year"], events["item"], events["max"]), (None, "{name} · {day}", 2)
        )
        self.assertEqual(events["default"], [])
        self.assertEqual([field["key"] for field in events["fields"]], ["name", "day", "kind"])
        for field in events["fields"]:
            self.assertEqual(set(field), set(start))
        name, day, kind = events["fields"]
        self.assertEqual((name["label"], name["pattern"]), ({"de": "Name"}, "[^<>]{1,30}"))
        self.assertEqual(
            (day["year"], day["hint"], day["default"]), (False, {"de": "Jedes Jahr."}, "")
        )
        self.assertEqual([option["value"] for option in kind["options"]], ["birthday", "other"])
        self.assertEqual((names["item"], names["max"]), ("{name}", 40))

    def test_other_types_describe_the_new_names_as_null(self) -> None:
        described = self.get("/api/v2/plugins/weather/describe")[1]
        for entry in described["settings"]:
            self.assertEqual((entry["year"], entry["fields"], entry["item"]), (None, None, None))

    def test_values_are_stored_and_emptied(self) -> None:
        changes = {"start": "2027-12-24", "events": [OMA, OPA]}
        status, state = self.post(PATH, {"settings": changes})
        self.assertEqual(status, 200)
        stored = next(p for p in state["plugins"] if p["id"] == "dates")["settings"]
        self.assertEqual(stored, {**changes, "names": []})
        on_disk = self.stored_settings()["plugins"]["dates"]["settings"]
        self.assertEqual((on_disk["start"], on_disk["events"]), ("2027-12-24", [OMA, OPA]))
        self.post(PATH, {"settings": {"events": [OPA, OMA]}})
        self.assertEqual(self.chosen()["events"], [OPA, OMA])
        self.post(PATH, {"settings": {"start": "", "events": []}})
        self.assertEqual(self.chosen(), {"start": "", "events": [], "names": []})

    def test_refusals_change_nothing(self) -> None:
        self.post(PATH, {"settings": {"start": "2027-01-01", "events": [OMA]}})
        before = self.chosen()
        bad: dict[str, list[Any]] = {
            "start": ["2027-02-29", "12-24", None, "morgen"],
            "events": [[OMA, OMA, OMA], [{**OMA, "name": ""}], [{"name": "Oma"}], OMA, None],
        }
        for key, values in bad.items():
            for value in values:
                status, answer = self.post(PATH, {"settings": {"start": "2028-01-01", key: value}})
                self.assertEqual((status, answer["error"]["code"]), (400, "invalid_setting"), value)
                self.assertIn(f"({key})", answer["error"]["message"])
        self.assertEqual(self.chosen(), before)

    def test_limits_of_a_list(self) -> None:
        forty = [{"name": f"Gast {number}"} for number in range(40)]
        self.assertEqual(self.post(PATH, {"settings": {"names": forty}})[0], 200)
        self.assertEqual(self.chosen()["names"], forty)
        self.assertEqual(self.post(PATH, {"settings": {"names": [*forty, forty[0]]}})[0], 400)
        self.post(PATH, {"settings": {"names": []}})
