"""What the list of widgets gets of each plugin (api_v2/plugin_listing.py, plugin_entry.py)."""

from __future__ import annotations

import unittest
from typing import Any

from service.frame_service.api_v2.plugin_listing import listing
from service.tests.plugin_support import BERLIN, parsed

ICON = {"path": "M2 2h20v20H2z", "color": "#ff375f"}
SUMMARY = {"de": "Schlagzeilen mit Foto.", "en": "Headlines with a photo."}
CREDIT = {"what": {"de": "Meldungen"}, "source": "Beispielfunk", "url": "https://example.org"}


def frame(language: str = "de", country: str = "DE", place: Any = BERLIN) -> dict[str, Any]:
    """Return the context of a frame."""
    return {"language": language, "country": country, "place": place}


class ListingTest(unittest.TestCase):
    """Row fields: subtitle, symbol, group, whether it runs here, coverage, sources."""

    def test_a_plain_plugin(self) -> None:
        fields = listing(parsed(), frame())
        self.assertEqual(
            fields,
            {
                "summary": "",
                "icon": None,
                "category": "other",
                "availability": "worldwide",
                "coverage": {
                    "scope": "worldwide",
                    "countries": [],
                    "languages": [],
                    "note": None,
                    "fits": True,
                    "misfit": None,
                },
                "sources": [],
            },
        )

    def test_a_described_plugin_in_the_language_of_the_frame(self) -> None:
        manifest = parsed(
            summary=SUMMARY,
            icon=ICON,
            category="news_money",
            content_languages=["de", "ar"],
            credits=[CREDIT, {**CREDIT, "what": {"de": "Bilder"}}, {**CREDIT, "source": "Zweite"}],
        )
        fields = listing(manifest, frame("en"))
        self.assertEqual(fields["summary"], "Headlines with a photo.")
        self.assertEqual((fields["icon"], fields["category"]), (ICON, "news_money"))
        languages = [{"code": "de", "name": "German"}, {"code": "ar", "name": "Arabic"}]
        self.assertEqual(fields["coverage"]["languages"], languages)
        self.assertEqual(fields["sources"], ["Beispielfunk", "Zweite"], "each source once")
        german = listing(manifest, frame("de"))["coverage"]["languages"]
        self.assertEqual([entry["name"] for entry in german], ["Deutsch", "Arabisch"])

    def test_countries_and_note(self) -> None:
        manifest = parsed(regions=["DE", "AT"], coverage={"de": "Nur Großstädte", "en": "Cities"})
        coverage = listing(manifest, frame("de"))["coverage"]
        self.assertEqual(coverage["scope"], "countries")
        self.assertEqual(
            coverage["countries"],
            [{"code": "DE", "name": "Deutschland"}, {"code": "AT", "name": "Österreich"}],
        )
        self.assertEqual(coverage["note"], "Nur Großstädte")
        self.assertEqual(listing(manifest, frame("fr"))["coverage"]["note"], "Cities")
        here = listing(manifest, frame())
        self.assertEqual((here["availability"], here["coverage"]["fits"]), ("local", True))
        away = listing(manifest, frame(country="FR"))
        self.assertEqual(away["availability"], "elsewhere")
        self.assertEqual((away["coverage"]["fits"], away["coverage"]["misfit"]), (False, "country"))

    def test_an_area_is_the_scope_even_with_countries(self) -> None:
        nowhere_near = parsed(regions=["NZ"], area=[-48, 165, -33, -175])
        coverage = listing(nowhere_near, frame(country="NZ"))["coverage"]
        self.assertEqual(coverage["scope"], "area")
        self.assertEqual(coverage["countries"], [{"code": "NZ", "name": "Neuseeland"}])
        self.assertEqual((coverage["fits"], coverage["misfit"]), (False, "area"))
        unknown_place = listing(nowhere_near, frame(country="NZ", place=None))
        self.assertEqual(unknown_place["availability"], "local")
        self.assertEqual(
            listing(parsed(area=[-48, 165, -33, -175]), frame())["coverage"]["scope"], "area"
        )

    def test_a_faulty_description_counts_as_worldwide(self) -> None:
        fields = listing(None, frame(country="FR"))
        self.assertEqual((fields["availability"], fields["category"]), ("worldwide", "other"))
        self.assertEqual((fields["coverage"]["fits"], fields["sources"]), (True, []))


if __name__ == "__main__":
    unittest.main()
