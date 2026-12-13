"""What the user chose for the place names of photos reaches the part that looks them up."""

from __future__ import annotations

import json
import os
import unittest
from typing import Any
from unittest import mock

from service.frame_service.api_v2.settings import accepted
from service.frame_service.app import App
from service.frame_service.paths import Paths
from tests.lib.temp import temp_dir

OWN_SERVICE = "https://orte.example.org/reverse"


class ConsentTest(unittest.TestCase):
    """Positions leave the device only after the user said yes. Either answer is a decision."""

    def test_switching_through_the_api_is_a_decision(self) -> None:
        for answer in (True, False):
            wanted = accepted({"place_names": answer}, set())
            self.assertEqual(wanted, {"place_names": answer, "place_names_decided": True})
        self.assertEqual(accepted({"place_names_service": ""}, set()), {"place_names_service": ""})

    def test_the_decision_cannot_be_sent_on_its_own(self) -> None:
        with self.assertRaises(ValueError):
            accepted({"place_names_decided": True}, set())


class WiringTest(unittest.TestCase):
    """The settings `place_names` and `place_names_service` apply at once and after a restart."""

    def app(self) -> App:
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.folder)}):
            return App(Paths.from_environment())

    def setUp(self) -> None:
        self.folder = temp_dir(self)

    def test_default_is_the_public_service_switched_off(self) -> None:
        app = self.app()
        self.assertEqual((app.places.enabled, app.places.service), (False, ""), "until asked")
        self.assertEqual(
            app.paths.sources.reverse_geocoding, "https://nominatim.openstreetmap.org/reverse"
        )

    def test_a_change_applies_at_once_and_after_a_restart(self) -> None:
        app = self.app()
        chosen = {"place_names": True, "place_names_decided": True}
        app.settings.change_core({**chosen, "place_names_service": OWN_SERVICE})
        self.assertEqual((app.places.enabled, app.places.service), (True, OWN_SERVICE))
        restarted = self.app()
        self.assertEqual((restarted.places.enabled, restarted.places.service), (True, OWN_SERVICE))
        app.settings.change_core({"place_names": False})
        self.assertEqual(app.places.enabled, False)

    def test_a_switch_left_on_by_an_older_version_is_no_consent(self) -> None:
        file = self.folder / "data/configuration" / "settings.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"core": {"place_names": True}}), encoding="utf-8")
        app = self.app()
        self.assertFalse(app.places.enabled)
        self.assertEqual(app.state.current()["slideshow"]["place_names"]["enabled"], False)

    def test_the_first_photo_with_a_position_asks_once(self) -> None:
        app = self.app()
        self.assertFalse(app.state.current()["slideshow"]["place_names"]["ask"])
        self.assertEqual(app.places.name_for(52.52, 13.405), "", "nothing is asked of the source")
        self.assertFalse(app.places._waiting, "not even queued")
        self.assertTrue(app.state.current()["slideshow"]["place_names"]["ask"])
        app.settings.change_core({"place_names": False, "place_names_decided": True})
        self.assertFalse(app.state.current()["slideshow"]["place_names"]["ask"], "decided: no")

    def test_stored_values_that_do_not_fit_count_as_the_default(self) -> None:
        stored: tuple[dict[str, Any], ...] = (
            {"place_names": "no", "place_names_service": "ftp://x"},
            {},
            {"place_names": 0},
        )
        for core in stored:
            file = self.folder / "data/configuration" / "settings.json"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps({"core": core}), encoding="utf-8")
            app = self.app()
            self.assertEqual((app.places.enabled, app.places.service), (False, ""), core)
            chosen = app.state.current()["slideshow"]["place_names"]
            self.assertEqual(chosen, {"enabled": False, "service": "", "ask": False}, core)
