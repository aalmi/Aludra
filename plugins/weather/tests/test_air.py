"""Air quality and pollen from the answer of the air quality address, inside and outside Europe."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path
from typing import Any

from plugins.weather import open_meteo

DATA = Path(__file__).parent / "data"


class Air(unittest.TestCase):
    """The pollen forecast covers Europe only. Elsewhere there is no value, which is not zero."""

    def setUp(self) -> None:
        recorded = json.loads((DATA / "air.json").read_text(encoding="utf-8"))
        self.answer: dict[str, Any] = copy.deepcopy(recorded)

    def test_zero_everywhere_in_europe_is_an_empty_list(self) -> None:
        self.assertEqual(open_meteo.read_air(self.answer), {"european_aqi": 19, "pollen": []})

    def test_no_value_at_all_is_none(self) -> None:
        # As Open-Meteo answered for New York on 7 December 2026: the index, but every kind null.
        nothing = {kind + "_pollen": None for kind in open_meteo.POLLEN_KINDS}
        self.answer["current"].update(nothing)
        self.assertEqual(open_meteo.read_air(self.answer), {"european_aqi": 19, "pollen": None})

    def test_one_value_is_enough_for_a_list(self) -> None:
        nothing = {kind + "_pollen": None for kind in open_meteo.POLLEN_KINDS}
        self.answer["current"].update({**nothing, "grass_pollen": 3})
        self.assertEqual(
            open_meteo.read_air(self.answer)["pollen"], [{"kind": "grass", "grains_m3": 3.0}]
        )


if __name__ == "__main__":
    unittest.main()
