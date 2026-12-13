"""Tests of what a description says for the settings page: summary, hints and the icon."""

from __future__ import annotations

import unittest

from service.frame_service.plugins.manifest import ManifestError, load_manifest
from service.tests.plugin_support import parsed, spec
from tests.lib.paths import REPO

ICON = {"path": "M4 16l5-5 3.5 3.5L20 7M15 7h5v5", "color": "#30d158"}


class LookRules(unittest.TestCase):
    """Summary, hint and icon are optional and checked like everything else."""

    def test_left_out(self) -> None:
        plain = parsed()
        self.assertEqual((plain.summary, plain.icon, spec("text").hint), ({}, None, {}))

    def test_texts_as_text_or_per_language(self) -> None:
        self.assertEqual(parsed(summary="Kurz gesagt.").summary, {"de": "Kurz gesagt."})
        hint = {"de": "Hilfe", "en": "Help"}
        self.assertEqual(spec("text", hint=hint).hint, hint)
        for bad in (5, {}, {"de": 1}):
            with self.assertRaises(ManifestError, msg=repr(bad)):
                parsed(summary=bad)
            with self.assertRaises(ManifestError, msg=repr(bad)):
                spec("text", hint=bad)

    def test_icon_is_a_path_and_a_colour(self) -> None:
        self.assertEqual(parsed(icon=ICON).icon, ICON)
        bad_icons = (
            "M4 4",
            {"path": "M4 4"},
            {**ICON, "path": "<svg onload=x>"},
            {**ICON, "path": ""},
            {**ICON, "path": "M1 1" * 400},
            {**ICON, "color": "green"},
            {**ICON, "color": "#12345"},
        )
        for bad in bad_icons:
            with self.assertRaises(ManifestError, msg=repr(bad)) as caught:
                parsed(icon=bad)
            self.assertIn("icon", str(caught.exception))

    def test_every_bundled_plugin_has_a_summary_and_an_icon(self) -> None:
        for directory in sorted(path.parent for path in (REPO / "plugins").glob("*/plugin.json")):
            manifest = load_manifest(directory)
            self.assertIn("de", manifest.summary, directory.name)
            self.assertIsNotNone(manifest.icon, directory.name)
