"""Tests of the setting types `date` and `list`: what a description may say, which values fit."""

from __future__ import annotations

import unittest
from typing import Any

from service.frame_service.plugins import values
from service.frame_service.plugins.manifest import ManifestError
from service.frame_service.plugins.setting_specs import SettingSpec
from service.tests.plugin_support import (
    CONTROLLED,
    GOOD,
    JournalCase,
    ManagerRig,
    parsed,
    set_answer,
    spec,
    write_plugin,
)

FIELDS: list[dict[str, Any]] = [
    {"key": "name", "type": "text", "label": {"de": "Name"}, "pattern": "[^<>]{1,30}"},
    {"key": "day", "type": "date", "year": False},
    {"key": "count", "type": "number", "min": 1, "max": 9, "default": 2},
    {"key": "yearly", "type": "switch"},
    {"key": "kind", "type": "choice", "options": ["birthday", "other"]},
]
ENTRY = {"name": "Oma", "day": "02-29", "count": 3, "yearly": True, "kind": "other"}


def events(**changes: Any) -> SettingSpec:
    """Return the checked list setting `k` over FIELDS, with the given changes."""
    return spec("list", **{"max": 3, "fields": FIELDS, **changes})


class DescriptionOfDatesAndLists(unittest.TestCase):
    """Every rule for `date` and `list` refuses its violation and names the setting."""

    def refused(self, message: str, kind: str = "list", **setting: Any) -> None:
        if kind == "list":
            setting = {"max": 3, "fields": FIELDS, **setting}
        with self.assertRaises(ManifestError, msg=repr(setting)) as caught:
            spec(kind, **setting)
        self.assertIn(message, str(caught.exception))

    def test_date_with_and_without_year(self) -> None:
        self.assertTrue(spec("date").year)
        self.assertFalse(spec("date", year=False).year)
        for bad in (0, "no", None):
            self.refused("setting k: year must be true or false", "date", year=bad)

    def test_good_list(self) -> None:
        setting = events(item="{name} · {day}", display_only=True)
        self.assertEqual((setting.max_items, setting.item), (3, "{name} · {day}"))
        self.assertEqual([field.type for field in setting.fields], [f["type"] for f in FIELDS])
        self.assertEqual(setting.fields[0].label, {"de": "Name"})
        self.assertEqual((setting.fields[1].year, setting.fields[2].maximum), (False, 9))
        self.assertTrue(setting.display_only)

    def test_without_item_the_first_field_is_the_row(self) -> None:
        self.assertEqual(events().item, "{name}")
        self.assertIsNone(spec("text").item)

    def test_max_is_required_and_small(self) -> None:
        self.refused("setting k: a list needs max", max=None)
        for bad in (0, 41, 2.5, "3", True):
            self.refused("setting k: max must be a small whole number", max=bad)
        self.assertEqual((events(max=1).max_items, events(max=40).max_items), (1, 40))

    def test_one_to_eight_fields(self) -> None:
        many = [{"key": f"f{number}", "type": "text"} for number in range(9)]
        for bad in (None, [], many, {"key": "name"}, "name"):
            self.refused("setting k: a list needs 1 to 8 fields", fields=bad)
        self.assertEqual(len(events(fields=many[:8]).fields), 8)
        self.refused("setting k: a field must be an object", fields=["name"])
        twice = [FIELDS[0], {"key": "name", "type": "switch"}]
        self.refused("setting k: a field key occurs twice", fields=twice)

    def test_fields_are_checked_like_settings(self) -> None:
        faults = {
            "field key 'Name' is not valid": {"key": "Name", "type": "text"},
            "field kind: a choice needs options": {"key": "kind", "type": "choice"},
            "field n: min must be a number": {"key": "n", "type": "number", "min": "1"},
            "field n: pattern is not a regular": {"key": "n", "type": "text", "pattern": "("},
            "field n: year must be true or false": {"key": "n", "type": "date", "year": 1},
            "field n: label must be a text": {"key": "n", "type": "text", "label": 5},
            "field n: display_only is not allowed": {"key": "n", "type": "text", "display_only": 1},
        }
        for message, field in faults.items():
            self.refused(f"setting k: {message}", fields=[field])

    def test_a_field_is_no_secret_search_place_or_list(self) -> None:
        inner = {"max": 2, "fields": [{"key": "a", "type": "text"}]}
        for kind in ("secret", "search", "place", "list", "colour"):
            message = f"setting k: field n: unknown type {kind!r}"
            self.refused(message, fields=[{"key": "n", "type": kind, **inner}])

    def test_item_names_only_fields_and_stays_short(self) -> None:
        self.refused("setting k: item names the unknown field 'date'", item="{name} {date}")
        self.refused("setting k: item names the unknown field ''", item="{}")
        for bad in ("", "x" * 101, 5, ["{name}"], "a\nb"):
            self.refused("setting k: item must be a text of at most 100", item=bad)
        self.assertEqual(events(item="x" * 100).item, "x" * 100)

    def test_the_message_names_the_list_among_other_settings(self) -> None:
        faulty = {"key": "events", "type": "list", "max": 2, "fields": [{"key": "a"}]}
        with self.assertRaises(ManifestError) as caught:
            parsed(settings=[{"key": "first", "type": "text"}, faulty])
        self.assertIn("setting events: field a: unknown type None", str(caught.exception))


class ValuesOfDatesAndLists(unittest.TestCase):
    """What a surface may send for a date and for a list."""

    def refused(self, setting: SettingSpec, *bad: Any) -> None:
        for value in bad:
            with self.assertRaises(values.InvalidValueError, msg=repr(value)) as caught:
                values.checked(setting, value)
            self.assertEqual(caught.exception.key, "k")

    def test_date_with_year(self) -> None:
        day = spec("date")
        for good in ("", "2027-12-24", "1900-01-01", "2199-12-31", "2028-02-29"):
            self.assertEqual(values.checked(day, good), good)
        self.refused(day, "1899-12-31", "2200-01-01", "2027-02-29", "2027-13-01", "2027-00-10")
        self.refused(day, "2027-04-31", "12-24", "2027-1-1", "24.12.2027", " 2027-12-24")
        self.refused(day, "2027-12-24\n", "٢٠٢٧-12-24", ["2027-12-24"], True, None, 20271224)

    def test_date_without_year(self) -> None:
        day = spec("date", year=False)
        for good in ("", "12-24", "02-29", "01-01", "12-31"):
            self.assertEqual(values.checked(day, good), good)
        self.refused(day, "02-30", "13-01", "00-10", "04-31", "2027-12-24", "1-1", "24.12.")
        self.refused(day, None, 1224, "12-24 ")

    def test_good_list_is_stored_in_the_order_given(self) -> None:
        second = {**ENTRY, "name": "  Opa ", "day": ""}
        stored = values.checked(events(), [ENTRY, second, ENTRY])
        self.assertEqual(stored, [ENTRY, {**second, "name": "Opa"}, ENTRY])
        self.assertEqual(values.checked(events(), []), [])

    def test_list_refusals(self) -> None:
        missing = {key: value for key, value in ENTRY.items() if key != "kind"}
        self.refused(events(), None, "x", ENTRY, [ENTRY] * 4, ["Oma"], [missing])
        self.refused(events(), [{**ENTRY, "extra": 1}], [[]], [None])

    def test_one_bad_field_refuses_the_whole_list_under_its_key(self) -> None:
        bad_fields = {"name": "", "day": "2027-12-24", "count": 10, "yearly": "ja", "kind": "none"}
        for key, value in bad_fields.items():
            self.refused(events(), [ENTRY, {**ENTRY, key: value}])
        self.refused(events(), [{**ENTRY, "name": "a<b"}], [{**ENTRY, "count": True}])

    def test_defaults(self) -> None:
        self.assertEqual(values.default_value(spec("date")), "")
        self.assertEqual(values.default_value(spec("date", default="2027-12-24")), "2027-12-24")
        self.assertEqual(values.default_value(spec("date", year=False, default="2027-12-24")), "")
        self.assertEqual(values.default_value(events()), [])
        self.assertEqual(values.default_value(events(default=[ENTRY])), [ENTRY])
        self.assertEqual(values.default_value(events(default=[{"name": "Oma"}])), [])
        self.assertEqual(values.default_value(events().fields[2]), 2)

    def test_a_list_stored_under_other_fields_falls_back_to_the_default(self) -> None:
        manifest = parsed(settings=[{"key": "k", "type": "list", "max": 3, "fields": FIELDS}])
        self.assertEqual(values.complete(manifest, {"k": [ENTRY]}), {"k": [ENTRY]})
        self.assertEqual(values.complete(manifest, {"k": [{"name": "Oma"}]}), {"k": []})


class ListsAndFetching(JournalCase):
    """A list is part of what a data part works from, unless it only concerns the display."""

    def fetches_after_a_change(self, **setting: Any) -> int:
        rig = ManagerRig(self)
        described = [{"key": "k", "type": "list", "max": 3, "fields": FIELDS, **setting}]
        set_answer(write_plugin(rig.plugins, "beta", CONTROLLED, settings=described), GOOD)
        manager = rig.build()
        manager.configure({"beta": {"enabled": True}})
        rig.step("beta")
        manager.configure({"beta": {"settings": {"k": [ENTRY]}}})
        rig.step("beta")
        self.assertEqual(manager.view("beta").settings, {"k": [ENTRY]})
        return len(rig.executor.jobs)

    def test_a_changed_list_makes_the_data_part_fetch(self) -> None:
        self.assertEqual(self.fetches_after_a_change(), 2)

    def test_a_list_for_the_display_only_does_not(self) -> None:
        self.assertEqual(self.fetches_after_a_change(display_only=True), 1)


if __name__ == "__main__":
    unittest.main()
