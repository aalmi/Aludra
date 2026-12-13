"""What a change of country would switch off and on, before anything is stored.

`GET /api/v2/countries/<code>/effect` runs the rule of plugins/pausing.py on a copy of the
settings and stores nothing.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from service.tests.api_support import ApiCase
from service.tests.plugin_support import BERLIN, description
from tests.lib.fixtures import CONFIGURATION

NEW_ZEALAND = [-48, 165, -33, -175]
WELLINGTON = {"name": "Wellington", "lat": -41.29, "lon": 174.78}
WASTE = {"id": "waste", "name": "Müllabfuhr"}


class CountryEffectTest(ApiCase):
    """The preview of a change of country through the API."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Add plugins of the user: one for New Zealand (by its area), one for Germany."""
        plain = {"network": [], "uses": [], "detail": False}
        far = description("far", regions=[], area=NEW_ZEALAND, **plain)
        zone = description("zone", regions=["DE"], name={"de": "Zone"}, **plain)
        for plugin in (far, zone):
            directory = data_dir / "data/plugins" / plugin["id"]
            directory.mkdir(parents=True)
            (directory / "plugin.json").write_text(json.dumps(plugin), encoding="utf-8")

    def setUp(self) -> None:
        """Every test starts in Berlin, Germany, and leaves it there."""
        self.addCleanup(self.post, "/api/v2/settings", {"country": "DE", "place": BERLIN})

    def effect(self, code: str) -> dict[str, Any]:
        status, answer, _ = self.get(f"/api/v2/countries/{code}/effect")
        self.assertEqual(status, 200)
        result: dict[str, Any] = answer
        return result

    def test_a_plugin_with_regions_would_pause_and_one_without_stays(self) -> None:
        answer = self.effect("FR")
        self.assertEqual(answer["country"], "FR")
        self.assertEqual(answer["would_pause"], [WASTE], "fuel is for Germany too, but off")
        self.assertIs(self.plugin("clock")["enabled"], True, "on, but runs everywhere")
        self.assertEqual(answer["would_return"], [])

    def test_the_same_country_changes_nothing(self) -> None:
        self.assertEqual(
            self.effect("DE"), {"country": "DE", "would_pause": [], "would_return": []}
        )

    def test_a_paused_plugin_would_return(self) -> None:
        self.post("/api/v2/settings", {"country": "FR"})
        answer = self.effect("DE")
        self.assertIn(WASTE, answer["would_return"])
        self.assertEqual(answer["would_pause"], [])
        self.assertEqual(self.effect("IT")["would_return"], [], "Italy is no home for it")

    def test_the_name_follows_the_language_of_the_frame(self) -> None:
        self.addCleanup(self.post, "/api/v2/settings", {"language": "de"})
        self.post("/api/v2/settings", {"language": "en"})
        names = [entry["name"] for entry in self.effect("FR")["would_pause"]]
        self.assertIn("Waste collection", names)

    def test_a_plugin_for_an_area_is_left_alone(self) -> None:
        self.post("/api/v2/settings", {"place": WELLINGTON, "country": "NZ"})
        self.post("/api/v2/plugins/far", {"enabled": True})
        self.addCleanup(self.post, "/api/v2/plugins/far", {"enabled": False})
        self.assertNotIn("far", [entry["id"] for entry in self.effect("FR")["would_pause"]])
        self.post("/api/v2/settings", {"place": BERLIN})
        paused = [entry["id"] for entry in self.state()["context"]["country_paused"]]
        self.assertIn("far", paused)
        self.assertEqual(self.effect("DE")["would_return"], [WASTE], "far stays out of Berlin")

    def test_the_order_of_the_user_then_by_id(self) -> None:
        self.post("/api/v2/plugins/zone", {"enabled": True})
        self.addCleanup(self.post, "/api/v2/plugins/zone", {"enabled": False})
        zone = {"id": "zone", "name": "Zone"}
        self.assertEqual(self.effect("FR")["would_pause"], [WASTE, zone], "unplaced: by id")
        self.post("/api/v2/plugins/zone", {"position": 0})
        self.assertEqual(self.effect("FR")["would_pause"], [zone, WASTE])
        self.post("/api/v2/settings", {"country": "FR"})
        self.assertEqual(self.effect("DE")["would_return"], [zone, WASTE])

    def test_an_unknown_country_is_not_found(self) -> None:
        for code in ("XK", "fr", "EU", "FRA", "ZZ"):
            status, answer, _ = self.get(f"/api/v2/countries/{code}/effect")
            self.assertEqual((status, answer["error"]["code"]), (404, "not_found"), code)

    def chosen(self) -> dict[str, Any]:
        """Return what a stored change of country would alter in the state.

        Not the revision: it rises with anything shown, also with what moves on its own
        meanwhile (the free space of the disk, plugin data still being fetched).
        """
        state = self.state()
        plugins = {p["id"]: (p["enabled"], p["settings"]) for p in state["plugins"]}
        return {"context": state["context"], "plugins": plugins}

    def test_nothing_is_stored(self) -> None:
        settings = self.stack.data_dir / CONFIGURATION / "settings.json"
        stored, written = self.stored_settings(), settings.stat().st_mtime_ns
        before = self.chosen()
        self.assertNotEqual(self.effect("FR")["would_pause"], [])
        self.effect("DE")
        self.assertEqual(self.stored_settings(), stored)
        self.assertEqual(settings.stat().st_mtime_ns, written)
        self.assertEqual(self.chosen(), before)
        self.assertEqual(self.state()["context"]["country"], "DE")


if __name__ == "__main__":
    unittest.main()
