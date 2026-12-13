"""The countries of the frame and the names of languages (countries.py, languages.name_of)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service import countries, languages
from service.tests.plugin_support import parsed
from tests.lib.temp import temp_dir

ZONE_TABLE = (
    "# a comment\nDE\t+5230+01322\tEurope/Berlin\tmost of Germany\nIT\t+4154+01229\tEurope/Rome\n"
)


class NamesTest(unittest.TestCase):
    """Every country and language has a name in every language of the frame."""

    def test_every_country_of_iso_3166_in_every_language(self) -> None:
        self.assertEqual(len(countries.codes()), 249)
        self.assertNotIn("XK", countries.codes(), "no code outside ISO 3166")
        for code, names in json.loads(countries.FILE.read_text(encoding="utf-8")).items():
            self.assertEqual(set(names), set(languages.codes()), code)

    def test_names_in_the_language_of_the_frame(self) -> None:
        self.assertEqual(countries.name("DE", "de"), "Deutschland")
        self.assertEqual(countries.name("DE", "fr"), "Allemagne")
        self.assertEqual(countries.name("DE", "ar"), "ألمانيا")
        self.assertEqual(countries.name("QQ", "de"), "QQ", "an unknown code is its own name")

    def test_names_of_languages(self) -> None:
        self.assertEqual(languages.name_of("ar", "de"), "Arabisch")
        self.assertEqual(languages.name_of("de", "en"), "German")
        self.assertEqual(languages.name_of("ja", "it"), "giapponese")
        self.assertEqual(languages.name_of("qq", "de"), "qq")
        names = json.loads(languages.NAMES_FILE.read_text(encoding="utf-8"))
        self.assertGreater(len(names), 180)
        for code, texts in names.items():
            self.assertEqual(set(texts), set(languages.codes()), code)

    def test_listed_by_name_with_accents_where_their_letter_is(self) -> None:
        listed = countries.listed(["EG", "AT", "AE", "ZA", "QQ", "AT"], "de")
        self.assertEqual([entry["code"] for entry in listed], ["EG", "AT", "ZA", "AE"])
        self.assertEqual(listed[0], {"code": "EG", "name": "Ägypten"})
        french = [entry["name"] for entry in countries.listed(["AE", "FR", "EG"], "fr")]
        self.assertEqual(french, ["Égypte", "Émirats arabes unis", "France"])

    def test_offered_from_regions_and_own_sources(self) -> None:
        manifests = [
            parsed(regions=["DE"]),
            parsed(source_countries=["FR", "DE"]),
            parsed(regions=["QQ"]),
            parsed(),
        ]
        offered = countries.offered(manifests, "en")
        self.assertEqual(
            offered, [{"code": "FR", "name": "France"}, {"code": "DE", "name": "Germany"}]
        )


class SuggestionTest(unittest.TestCase):
    """A chosen time zone first, then the language. Without a table no suggestion from the zone."""

    def zones(self, content: bytes | None) -> None:
        directory = temp_dir(self)
        if content is not None:
            (directory / countries.ZONE_TABLE).write_bytes(content)
        patcher = mock.patch("zoneinfo.TZPATH", (str(directory), str(Path(directory) / "none")))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_from_a_chosen_time_zone(self) -> None:
        self.zones(ZONE_TABLE.encode())
        self.assertEqual(countries.suggested({"time_zone": "Europe/Rome"}, "de"), "IT")
        self.assertEqual(countries.suggested({"time_zone": "Europe/Berlin"}, "fr"), "DE")

    def test_from_the_language_without_a_chosen_zone(self) -> None:
        self.zones(ZONE_TABLE.encode())
        self.assertEqual(countries.suggested({}, "it"), "IT")
        self.assertEqual(countries.suggested({"time_zone": "Asia/Nowhere"}, "en"), "US")
        self.assertIsNone(countries.suggested({}, "ar"))

    def test_without_the_table_or_with_a_broken_one(self) -> None:
        for content in (None, b"\xff\xfe broken", b"#" * (countries.ZONE_TABLE_MAX + 1)):
            self.zones(content)
            with self.subTest(content=None if content is None else content[:8]):
                self.assertEqual(countries.suggested({"time_zone": "Europe/Rome"}, "fr"), "FR")
                self.assertIsNone(countries.suggested({"time_zone": "Europe/Rome"}, "ar"))


if __name__ == "__main__":
    unittest.main()
