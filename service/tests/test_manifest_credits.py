"""Tests of what a description says about where its data come from: `credits`."""

from __future__ import annotations

import unittest
from typing import Any

from service.frame_service.plugins.manifest import ManifestError, load_manifest
from service.tests.plugin_support import parsed
from tests.lib.paths import REPO

CREDIT = {"what": {"de": "Gezeiten"}, "source": " Pegel Nord ", "licence": "CC0"}
ADDRESS = "https://pegel.example.org/daten/"


class CreditRules(unittest.TestCase):
    """A source has a name and says what it delivers. Licence and address are optional."""

    def refused(self, message: str, *bad: Any) -> None:
        for value in bad:
            with self.assertRaises(ManifestError, msg=repr(value)) as caught:
                parsed(credits=value)
            self.assertIn(message, str(caught.exception))

    def test_left_out(self) -> None:
        self.assertEqual(parsed().credits, ())

    def test_checked_and_completed(self) -> None:
        good = parsed(credits=[CREDIT, {**CREDIT, "url": ADDRESS, "licence": ""}])
        first = {"what": {"de": "Gezeiten"}, "source": "Pegel Nord", "licence": "CC0", "url": ""}
        self.assertEqual(good.credits, (first, {**first, "licence": "", "url": ADDRESS}))
        self.assertEqual(
            parsed(credits=[{**CREDIT, "what": "Gezeiten"}]).credits[0]["what"], {"de": "Gezeiten"}
        )

    def test_what_does_not_fit_is_refused(self) -> None:
        self.refused("credits must be a short list", {}, "x", [CREDIT] * 21)
        self.refused("credits: an entry must be an object", ["Pegel Nord"])
        sources = ("", "  ", None, 7, "x" * 81)
        self.refused(
            "credits: source must be a short text",
            *([{**CREDIT, "source": bad}] for bad in sources),
        )
        self.refused("credits: licence must be a short text", [{**CREDIT, "licence": 7}])
        addresses = ("http://pegel.example.org", "pegel.example.org", "https://a.example/?q=1", 7)
        self.refused("credits: url is not valid", *([{**CREDIT, "url": bad}] for bad in addresses))
        self.refused("credits: what must be a text", [{**CREDIT, "what": {}}], [{"source": "x"}])

    def test_every_bundled_plugin_that_asks_hosts_names_its_sources_in_german(self) -> None:
        for directory in sorted(path.parent for path in (REPO / "plugins").glob("*/plugin.json")):
            manifest = load_manifest(directory)
            self.assertEqual(bool(manifest.network), bool(manifest.credits), directory.name)
            for credit in manifest.credits:
                self.assertTrue(credit["what"].get("de"), directory.name)
