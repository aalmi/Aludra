"""What follows a change of the settings applies what is stored, not what the change left.

The store calls its listeners after the change, outside its lock: of two changes at the same
moment, the reaction to the first may come last. It must not bring back the first value.
"""

from __future__ import annotations

import os
import unittest
from typing import Any
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from tests.lib.temp import temp_dir

Documents = tuple[dict[str, Any], dict[str, Any]]


class LateReactionTest(unittest.TestCase):
    """The reaction to an older change, arriving after a newer one, keeps the newer one."""

    def setUp(self) -> None:
        folder = temp_dir(self)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(folder)}):
            self.app = App(Paths.from_environment())

    def change(self, **core: Any) -> Documents:
        """Change core settings. Return the documents before and after, as a listener gets them."""
        return self.app.settings.change(lambda document: document["core"].update(core))

    def test_place_names(self) -> None:
        first = self.change(place_names=True, place_names_decided=True)
        self.change(place_names=False)
        self.app._settings_changed(*first)  # the listener of the first change, late
        self.assertFalse(self.app.places.enabled)

    def test_time_zone(self) -> None:
        with mock.patch.object(self.app.time_zone, "apply") as applied:
            first = self.change(time_zone="Asia/Tokyo")
            self.change(time_zone="Europe/Lisbon")
            self.app._settings_changed(*first)
        self.assertEqual(applied.call_args_list[-1], mock.call("Europe/Lisbon"))

    def test_brightness_follows_the_change(self) -> None:
        with mock.patch.object(self.app.screen, "follow_brightness") as followed:
            self.change(brightness=40)
            self.change(interval_s=30)
        self.assertEqual(followed.call_count, 1, "only where the brightness changed")


if __name__ == "__main__":
    unittest.main()
