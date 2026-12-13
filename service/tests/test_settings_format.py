"""A device keeps what it chose when a default changes (frame_service/settings_format.py)."""

from __future__ import annotations

import json
import unittest
from typing import Any

from service.frame_service import settings_format
from service.frame_service.settings import SettingsStore, defaults
from service.frame_service.write_window import WriteWindow
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

DECIDED = {"country_decided": True}


class FormatTest(unittest.TestCase):
    """Bringing a document of an older format up to date."""

    def test_news_of_an_older_device_is_left_as_it_was(self) -> None:
        # The switches of the news sources are gone from the plugin: nothing is added for them.
        news = {"enabled": True, "settings": {"category": "tech", "source_heise": False}}
        new = settings_format.up_to_date({"plugins": {"news": news}})
        self.assertEqual(new, {"plugins": {"news": news}, "format": 3})

    def test_news_of_the_current_format_chooses_for_itself(self) -> None:
        two = {"format": 2, "plugins": {"news": {"enabled": True}}}
        self.assertEqual(settings_format.up_to_date(two)["plugins"], two["plugins"])
        current = {"format": 3, "plugins": {"news": {"enabled": True}}}
        self.assertEqual(settings_format.up_to_date(current), current)

    def test_a_device_without_news_gets_no_sources(self) -> None:
        olds: list[dict[str, Any]] = [
            {"plugins": {"clock": {"enabled": True}}},
            {"plugins": []},
        ]
        for old in olds:
            self.assertEqual(settings_format.up_to_date(old), {**old, "format": 3}, old)

    def test_a_device_that_was_set_up_keeps_its_country(self) -> None:
        for chosen in ({"country": "AT"}, {"language": "en"}, {"brightness": 40}):
            new = settings_format.up_to_date({"format": 2, "core": chosen, "plugins": {}})
            self.assertEqual(new["core"], {**chosen, **DECIDED}, chosen)
        one = settings_format.up_to_date({"core": {"interval_s": 20}})
        self.assertEqual(one["core"], {"interval_s": 20, **DECIDED})

    def test_a_device_without_a_choice_is_asked_for_its_country(self) -> None:
        self.assertEqual(settings_format.up_to_date({}), {"format": 3})
        # What an own build with a reused base system still carries: the initial settings of
        # format 2, plugins on, nothing chosen in the core (build/build.sh).
        reused = {"core": {}, "format": 2, "order": [], "plugins": {"clock": {"enabled": True}}}
        self.assertEqual(settings_format.up_to_date(reused), {**reused, "format": 3})
        odds: tuple[Any, ...] = ("broken", [], None, 5)
        for odd in odds:
            new = settings_format.up_to_date({"format": 2, "core": odd})
            self.assertEqual(new, {"format": 3, "core": odd}, odd)

    def test_a_newer_or_odd_format(self) -> None:
        newer = {"format": 4, "plugins": {"news": {}}}
        self.assertEqual(settings_format.up_to_date(newer), newer)
        for odd in ("2", True, None, 1.5):
            self.assertEqual(settings_format.format_of({"format": odd}), 1, odd)

    def test_a_new_image_starts_in_the_current_format(self) -> None:
        initial = json.loads((REPO / "build/initial-settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings_format.format_of(initial), settings_format.FORMAT)
        self.assertNotIn("news", initial["plugins"])


class StoreTest(unittest.TestCase):
    """The store reads an old file in the current format and writes that with the next change."""

    def test_old_file_is_kept_and_written_in_the_new_format(self) -> None:
        path = temp_dir(self) / "settings.json"
        old: dict[str, Any] = {"core": {}, "plugins": {"news": {"enabled": True}}, "order": []}
        path.write_text(json.dumps(old), encoding="utf-8")
        store = SettingsStore(path, WriteWindow(active=False), defaults(0))
        self.assertNotIn("settings", store.get()["plugins"]["news"])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), old, "read, not written")
        store.change_core({"interval_s": 20})
        stored = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(stored["format"], 3)
        self.assertNotIn("country_decided", stored["core"], "nothing was chosen before")
        self.assertEqual(stored["plugins"]["news"], {"enabled": True})
        again = SettingsStore(path, WriteWindow(active=False), defaults(0))
        self.assertEqual(again.get(), store.get())

    def test_a_device_that_was_set_up_is_not_asked_after_the_update(self) -> None:
        path = temp_dir(self) / "settings.json"
        old = {"format": 2, "core": {"language": "fr"}, "plugins": {}, "order": []}
        path.write_text(json.dumps(old), encoding="utf-8")
        store = SettingsStore(path, WriteWindow(active=False), defaults(0))
        self.assertIs(store.core()["country_decided"], True)
        fresh = temp_dir(self) / "fresh.json"
        fresh.write_text((REPO / "build/initial-settings.json").read_text(encoding="utf-8"))
        new = SettingsStore(fresh, WriteWindow(active=False), defaults(0))
        self.assertIs(new.core()["country_decided"], False)


if __name__ == "__main__":
    unittest.main()
