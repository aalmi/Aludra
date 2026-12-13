"""Plugins that do not run where the frame stands.

They are switched off when country or place change and come back when they fit again
(plugins/pausing.py), cannot be switched on (`not_available_here`), and keep their settings.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from service.frame_service.plugins import pausing
from service.frame_service.plugins.catalog import CatalogEntry
from service.frame_service.settings import defaults
from service.tests.api_support import ApiCase
from service.tests.plugin_support import BERLIN, description, parsed
from tests.lib.fixtures import STREET_ID

NEW_ZEALAND = [-48, 165, -33, -175]
WELLINGTON = {"name": "Wellington", "lat": -41.29, "lon": 174.78}


def catalog(**manifests: dict[str, Any]) -> dict[str, CatalogEntry]:
    """Return a catalog of plugins with the given changes to a valid description."""
    return {
        name: CatalogEntry(name, "builtin", Path("/nowhere"), parsed(**changes), None)
        for name, changes in manifests.items()
    }


class FollowTest(unittest.TestCase):
    """What a change of the core does to the document (in the same write)."""

    plugins = catalog(waste={"regions": ["DE"]}, far={"area": NEW_ZEALAND}, clock={})

    def follow(self, document: dict[str, Any], **after: Any) -> dict[str, Any]:
        """Change the core as change_core does, then let the plugins follow."""
        before = {**defaults(0), "place": BERLIN, **document["core"]}
        document["core"].update(after)
        pausing.follow(self.plugins, before, {**before, **after}, document)
        return document

    def document(self, **core: Any) -> dict[str, Any]:
        """Return a document in Berlin: `far` is off there, the others on."""
        chosen = {name: {"enabled": True, "settings": {"x": 1}} for name in ("waste", "clock")}
        return {"core": core, "plugins": {**chosen, "far": {"enabled": False}}}

    def test_a_change_of_country_pauses_and_returns(self) -> None:
        moved = self.follow(self.document(), country="FR")
        self.assertEqual(moved["core"]["country_paused"], ["waste"])
        self.assertIs(moved["plugins"]["waste"]["enabled"], False)
        self.assertEqual(moved["plugins"]["waste"]["settings"], {"x": 1}, "nothing is deleted")
        self.assertIs(moved["plugins"]["clock"]["enabled"], True)
        back = self.follow(moved, country="DE")
        self.assertNotIn("country_paused", back["core"], "an empty list is the default")
        self.assertIs(back["plugins"]["waste"]["enabled"], True)

    def test_a_change_of_place_pauses_for_the_area(self) -> None:
        there = self.follow(self.document(), place=WELLINGTON)
        self.assertNotIn("country_paused", there["core"], "off by hand: not paused")
        there["plugins"]["far"]["enabled"] = True
        home = self.follow(there, place=BERLIN)
        self.assertEqual(home["core"]["country_paused"], ["far"])
        unknown = self.follow(home, place=None)
        self.assertIs(
            unknown["plugins"]["far"]["enabled"], True, "without a place: only the country"
        )

    def test_nothing_happens_without_a_change_of_country_or_place(self) -> None:
        document = self.follow(self.document(country="FR"), brightness=40)
        self.assertEqual(document["plugins"], self.document()["plugins"])
        self.assertNotIn("country_paused", document["core"])

    def test_the_large_area_goes_back_to_the_photos(self) -> None:
        moved = self.follow(self.document(main="waste"), country="FR")
        self.assertNotIn("main", moved["core"])
        kept = self.follow(self.document(main="clock"), country="FR")
        self.assertEqual(kept["core"]["main"], "clock")

    def test_plugins_no_longer_there_are_forgotten(self) -> None:
        document = self.document(country="FR", country_paused=["gone", "waste"])
        document["plugins"]["waste"]["enabled"] = False
        back = self.follow(document, country="DE")
        self.assertNotIn("country_paused", back["core"])
        self.assertEqual(pausing.forgotten(["a", "b"], "a"), ["b"])

    def test_at_most_64_are_remembered_the_oldest_are_forgotten(self) -> None:
        many = catalog(**{f"p{number:02d}": {"regions": ["DE"]} for number in range(70)})
        document = {"core": {}, "plugins": {name: {"enabled": True} for name in many}}
        before = {**defaults(0), "place": BERLIN}
        pausing.follow(many, before, {**before, "country": "FR"}, document)
        self.assertEqual(document["core"]["country_paused"], [f"p{n:02d}" for n in range(6, 70)])
        self.assertFalse(any(chosen["enabled"] for chosen in document["plugins"].values()))

    def test_remembered_and_on_at_once(self) -> None:
        """A state written by hand: the plugin is remembered once, and on where it runs."""
        document = self.document(country_paused=["waste"])
        moved = self.follow(document, country="FR")
        self.assertEqual(moved["core"]["country_paused"], ["waste"])
        self.assertIs(moved["plugins"]["waste"]["enabled"], False)
        home = self.follow(self.document(country="FR", country_paused=["waste"]), country="DE")
        self.assertNotIn("country_paused", home["core"])
        self.assertIs(home["plugins"]["waste"]["enabled"], True)


class CountryChangeTest(ApiCase):
    """Through the API: pausing, bringing back, refusing, and the state."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Add a plugin of the user for New Zealand only (by its area)."""
        directory = data_dir / "data/plugins/far"
        directory.mkdir(parents=True)
        far = description("far", regions=[], network=[], uses=[], detail=False, area=NEW_ZEALAND)
        (directory / "plugin.json").write_text(json.dumps(far), encoding="utf-8")

    def setUp(self) -> None:
        """Every test starts in Berlin, Germany, and leaves it there."""
        self.addCleanup(self.post, "/api/v2/settings", {"country": "DE", "place": BERLIN})

    def entry(self, state: dict[str, Any], identifier: str) -> dict[str, Any]:
        found: dict[str, Any] = next(p for p in state["plugins"] if p["id"] == identifier)
        return found

    def test_moving_away_and_back(self) -> None:
        status, state = self.post("/api/v2/settings", {"country": "FR"})
        self.assertEqual(status, 200)
        self.assertEqual(state["context"]["country_name"], "Frankreich")
        self.assertIs(state["context"]["country_ask"], False)
        paused = [{"id": "waste", "name": "Müllabfuhr", "reason": "country"}]
        self.assertEqual(state["context"]["country_paused"], paused)
        waste = self.entry(state, "waste")
        self.assertEqual((waste["enabled"], waste["availability"]), (False, "elsewhere"))
        self.assertEqual(waste["settings"]["street"]["value"], STREET_ID, "settings stay")
        _, state = self.post("/api/v2/settings", {"country": "DE"})
        self.assertEqual(state["context"]["country_paused"], [])
        self.assertEqual(self.entry(state, "waste")["enabled"], True)

    def test_switching_on_elsewhere_is_refused_and_nothing_stored(self) -> None:
        self.post("/api/v2/settings", {"country": "FR"})
        street = {"value": "2002", "label": "Hafen"}
        body = {"enabled": True, "settings": {"street": street}}
        status, answer = self.post("/api/v2/plugins/waste", body)
        self.assertEqual((status, answer["error"]["code"]), (422, "not_available_here"))
        self.assertEqual(self.plugin("waste")["settings"]["street"]["value"], STREET_ID)
        status, state = self.post("/api/v2/plugins/waste", {"settings": {"street": street}})
        self.assertEqual((status, self.entry(state, "waste")["settings"]["street"]), (200, street))
        self.post(
            "/api/v2/plugins/waste", {"settings": {"street": {"value": STREET_ID, "label": "x"}}}
        )

    def test_switched_off_by_hand_it_does_not_come_back(self) -> None:
        self.post("/api/v2/settings", {"country": "FR"})
        status, state = self.post("/api/v2/plugins/waste", {"enabled": False})
        self.assertEqual((status, state["context"]["country_paused"]), (200, []))
        _, state = self.post("/api/v2/settings", {"country": "DE"})
        self.assertIs(self.entry(state, "waste")["enabled"], False)
        self.post("/api/v2/plugins/waste", {"enabled": True})

    def test_the_place_decides_for_an_area(self) -> None:
        status, answer = self.post("/api/v2/plugins/far", {"enabled": True})
        self.assertEqual((status, answer["error"]["code"]), (422, "not_available_here"))
        self.post("/api/v2/settings", {"place": WELLINGTON, "country": "NZ"})
        status, state = self.post("/api/v2/plugins/far", {"enabled": True})
        self.assertEqual((status, self.entry(state, "far")["availability"]), (200, "worldwide"))
        _, state = self.post("/api/v2/settings", {"place": BERLIN})
        paused = [entry["id"] for entry in state["context"]["country_paused"]]
        self.assertIn("far", paused)
        far = next(entry for entry in state["context"]["country_paused"] if entry["id"] == "far")
        self.assertEqual(far["reason"], "area")
        self.assertEqual(self.entry(state, "far")["coverage"]["misfit"], "area")
        _, state = self.post("/api/v2/settings", {"place": None})
        self.assertIs(
            self.entry(state, "far")["enabled"], True, "without a place: only the country"
        )
        self.post("/api/v2/plugins/far", {"enabled": False})

    def test_the_large_area_goes_back_to_the_photos(self) -> None:
        self.addCleanup(self.post, "/api/v2/settings", {"main": "photos"})
        _, state = self.post("/api/v2/settings", {"main": "waste"})
        self.assertEqual(state["layout"]["main"], "waste")
        _, state = self.post("/api/v2/settings", {"country": "FR"})
        self.assertEqual(state["layout"]["main"], "photos")
        self.assertNotIn("main", self.stored_settings()["core"])
        _, state = self.post("/api/v2/settings", {"country": "DE"})
        self.assertEqual(
            (state["layout"]["main"], self.entry(state, "waste")["enabled"]), ("photos", True)
        )

    def test_countries(self) -> None:
        status, answer, _ = self.get("/api/v2/countries")
        self.assertEqual(status, 200)
        self.assertEqual((answer["current"], answer["suggested"]), ("DE", "DE"))
        self.assertIn({"code": "DE", "name": "Deutschland"}, answer["offered"])
        self.assertEqual(len(answer["all"]), 249)
        self.assertEqual(answer["all"][0]["name"], "Afghanistan")


if __name__ == "__main__":
    unittest.main()
