"""The service takes the days that the rows of phone and tablet offer (moment_cases.json)."""

from __future__ import annotations

import json
import unittest

from service.frame_service.plugins import values
from service.frame_service.plugins.setting_specs import SettingSpec
from tests.lib.paths import REPO

CASES = json.loads((REPO / "tests/moment_cases.json").read_text(encoding="utf-8"))


class MomentCasesTest(unittest.TestCase):
    """Both surfaces work through the same table: the limits must be the service's."""

    def test_limits_are_those_of_the_table(self) -> None:
        limits = CASES["limits"]
        self.assertEqual(limits["firstYear"], values.FIRST_YEAR)
        self.assertEqual(limits["lastYear"], values.LAST_YEAR)
        self.assertEqual(limits["leapYear"], values.LEAP_YEAR)

    def test_days_are_taken_or_refused(self) -> None:
        for case in CASES["service"]:
            spec = SettingSpec(key="day", type="date", label={"de": "Tag"}, year=case["year"])
            with self.subTest(case["name"]):
                if case["valid"]:
                    self.assertEqual(case["value"], values.checked(spec, case["value"]))
                else:
                    with self.assertRaises(values.InvalidValueError):
                        values.checked(spec, case["value"])

    def test_every_day_a_surface_offers_is_taken(self) -> None:
        """A day made of the first and last year and a leap day is accepted as it is stored."""
        spec = SettingSpec(key="day", type="date", label={"de": "Tag"})
        for case in CASES["days"]:
            if case["withYear"]:
                expect = case["expect"]
                stored = f"{expect['year']:04d}-{expect['month']:02d}-{expect['day']:02d}"
                with self.subTest(case["name"]):
                    self.assertEqual(stored, values.checked(spec, stored))


if __name__ == "__main__":
    unittest.main()
