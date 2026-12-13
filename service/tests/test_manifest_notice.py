"""`notice` of plugin.json: a condition of the use of a plugin."""

from __future__ import annotations

import json
import unittest

from service.frame_service.plugins.manifest import ManifestError, load_manifest
from service.tests.plugin_support import parsed
from service.tests.test_manifest import BUNDLED
from tests.lib.paths import REPO


class Notice(unittest.TestCase):
    """A text per language, shown below the switch of the plugin."""

    def test_text_or_texts_per_language(self) -> None:
        self.assertEqual(parsed(notice="Auf eigene Gefahr.").notice, {"de": "Auf eigene Gefahr."})
        self.assertEqual(parsed().notice, {})
        bad: object
        for bad in (5, [], {"de": 1}):
            with self.assertRaisesRegex(ManifestError, "notice must be a text"):
                parsed(notice=bad)

    def test_only_waste_names_a_condition_of_its_use(self) -> None:
        """The terms of its source are unclear. It is shipped, but off."""
        notices = {path.name: load_manifest(path).notice for path in BUNDLED}
        self.assertEqual({name for name, notice in notices.items() if notice}, {"waste"})
        self.assertIn("eigene Verantwortung", notices["waste"]["de"])
        self.assertEqual(set(notices["waste"]), {"de", "en", "es", "it", "fr", "ar"})
        initial = json.loads((REPO / "build/initial-settings.json").read_text(encoding="utf-8"))
        self.assertNotIn("waste", initial["plugins"], "off on a new device")


if __name__ == "__main__":
    unittest.main()
