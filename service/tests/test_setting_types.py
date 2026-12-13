"""Values of every JSON type in every setting: refused as a value that does not fit, nothing else.

Before, `{"main": []}` raised TypeError and a latitude of 400 digits OverflowError: the API
answered 500, and a settings file edited by hand with such a value stopped every start.
"""

from __future__ import annotations

import unittest
from typing import Any

from service.frame_service.api_v2.settings import ACCEPTED, InvalidSettingError, accepted
from service.frame_service.plugins import values
from service.frame_service.plugins.setting_specs import SettingSpec
from service.frame_service.settings import CHECKS, checked, valid_core

HUGE = 10**400  # JSON allows it, float() does not
ODD_VALUES: tuple[Any, ...] = (
    None,
    True,
    0,
    -1,
    HUGE,
    1.5,
    "",
    "x" * 300,
    [],
    [1, [2]],
    {},
    {"name": "Ort", "lat": HUGE, "lon": 0},
    {"name": "Ort", "lat": 0, "lon": -HUGE},
    {"name": [], "lat": [], "lon": {}},
    {"value": {}, "label": []},
)
FIELD = SettingSpec("field", "text", {})
SPECS = (
    SettingSpec("text", "text", {}, pattern="[a-z]+"),
    SettingSpec("number", "number", {}, minimum=0, maximum=10),
    SettingSpec("switch", "switch", {}),
    SettingSpec("choice", "choice", {}, options=({"value": "a", "label": {}},)),
    SettingSpec("place", "place", {}),
    SettingSpec("search", "search", {}),
    SettingSpec("many", "search", {}, max_items=3),
    SettingSpec("date", "date", {}),
    SettingSpec("list", "list", {}, max_items=3, fields=(FIELD,)),
)


class CoreSettingTest(unittest.TestCase):
    """The core settings refuse an odd value with ValueError (400), whatever its type."""

    def assert_accepted_or_invalid(self, key: str, value: Any) -> None:
        try:
            accepted({key: value}, {"weather"})
        except InvalidSettingError as error:
            self.assertEqual(error.key, key)

    def test_the_api_refuses_every_odd_value_as_invalid(self) -> None:
        for key in sorted(ACCEPTED):
            for value in ODD_VALUES:
                self.assert_accepted_or_invalid(key, value)

    def test_main_of_another_type(self) -> None:
        others: tuple[Any, ...] = ([], {}, ["weather"], 5)
        for value in others:
            with self.assertRaises(InvalidSettingError, msg=repr(value)):
                accepted({"main": value}, {"weather"})
        self.assertEqual(accepted({"main": "weather"}, {"weather"}), {"main": "weather"})

    def test_a_position_beyond_any_float(self) -> None:
        with self.assertRaises(ValueError):
            checked("place", {"name": "Ort", "lat": HUGE, "lon": 0})

    def test_a_file_with_odd_values_falls_back_to_the_defaults(self) -> None:
        for value in ODD_VALUES:
            stored = valid_core(dict.fromkeys(CHECKS, value))
            for key, kept in stored.items():
                self.assertEqual(checked(key, kept), kept, (key, value))


class PluginSettingTest(unittest.TestCase):
    """The settings of plugins refuse an odd value with InvalidValueError (400)."""

    def assert_checked_or_invalid(self, spec: SettingSpec, value: Any) -> None:
        try:
            values.checked(spec, value)
        except values.InvalidValueError as error:
            self.assertEqual(error.key, spec.key)

    def test_every_type_refuses_odd_values_as_invalid(self) -> None:
        for spec in SPECS:
            for value in ODD_VALUES:
                self.assert_checked_or_invalid(spec, value)

    def test_a_place_beyond_any_float(self) -> None:
        with self.assertRaises(values.InvalidValueError):
            values.checked(SPECS[4], {"name": "Ort", "lat": HUGE, "lon": 0})


if __name__ == "__main__":
    unittest.main()
