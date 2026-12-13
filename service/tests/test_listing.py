"""The fields of a plugin for the list of the settings: what they accept and how they refuse.

`category`, `content_languages`, `coverage` and `source_countries`. The contract: docs/plugins.md.
"""

from __future__ import annotations

import unittest
from typing import Any

from service.frame_service.plugins import listing
from service.frame_service.plugins.listing import ListingError
from service.frame_service.plugins.manifest import ManifestError
from service.tests.plugin_support import parsed

COVERAGE = {"de": "Nur US-Börsen", "en": "US exchanges only"}


class Listing(unittest.TestCase):
    """Each field takes what the contract allows and names the fault of anything else."""

    def refused(self, check: Any, raw: Any, message: str) -> None:
        with self.assertRaises(ListingError, msg=repr(raw)) as caught:
            check(raw)
        self.assertIn(message, str(caught.exception))

    def test_without_the_fields_the_plugin_is_other_and_covers_nothing_special(self) -> None:
        self.assertEqual(
            listing.fields({}),
            {"category": "other", "content_languages": (), "coverage": {}, "source_countries": ()},
        )

    def test_every_category_of_the_list(self) -> None:
        for name in ("time_weather", "news_money", "home", "other"):
            self.assertEqual(listing.category(name), name)
        for wrong in ("weather", "Home", "", 1, ["home"]):
            self.refused(listing.category, wrong, "category must be one of time_weather")

    def test_content_languages(self) -> None:
        self.assertEqual(listing.content_languages(["de", "ar"]), ("de", "ar"))
        self.assertEqual(listing.content_languages([]), ())
        for wrong in (["DE"], ["deu"], ["d"], [1], "de", {"de": 1}):
            self.refused(listing.content_languages, wrong, "a list of codes like [a-z]{2}")
        self.refused(listing.content_languages, ["de", "ar", "de"], "names a code twice")

    def test_at_most_twelve_languages(self) -> None:
        twelve = [chr(97 + index) * 2 for index in range(12)]
        self.assertEqual(len(listing.content_languages(twelve)), 12)
        self.refused(listing.content_languages, [*twelve, "zz"], "may name at most 12")

    def test_coverage(self) -> None:
        self.assertEqual(listing.coverage(COVERAGE), COVERAGE)
        self.assertEqual(listing.coverage({"de": "x" * 60}), {"de": "x" * 60})
        self.refused(listing.coverage, {"de": "x" * 61}, "the text for de has more than 60")
        self.assertEqual(listing.coverage({"fr": f"  {'x' * 60} "}), {"fr": "x" * 60})
        signs = {"fr": "Bourses\u00a0US\u202funiquement", "ar": "\u200fفقط\u200e regio\u200ciT"}
        self.assertEqual(listing.coverage(signs), signs)
        plain: tuple[Any, ...] = ("Nur US-Börsen", {}, ["Nur US-Börsen"])
        for wrong in plain:
            self.refused(listing.coverage, wrong, "coverage must be an object of texts")
        broken: tuple[Any, ...] = (
            {"de": ""},
            {"de": "  "},
            {"de": 3},
            {"de": "zwei\nZeilen"},
            {"de": "zwei\u2028Zeilen"},
            {"de": "Ende\u2029"},
            {"de": "mit\x00Null"},
        )
        for wrong in broken:
            self.refused(listing.coverage, wrong, "coverage: the text for de is not valid")
        for key in (1, "DE", "deu", ""):
            self.refused(listing.coverage, {key: "x"}, "is no code like [a-z]{2}")

    def test_source_countries(self) -> None:
        self.assertEqual(listing.source_countries(["DE", "FR"]), ("DE", "FR"))
        for wrong in (["de"], ["DEU"], "DE", [None]):
            self.refused(listing.source_countries, wrong, "a list of codes like [A-Z]{2}")
        self.refused(listing.source_countries, ["DE", "DE"], "names a code twice")
        many = [chr(65 + first) + chr(65 + second) for first in range(26) for second in range(10)]
        self.refused(listing.source_countries, many, "may name at most 250")


class InTheDescription(unittest.TestCase):
    """The fields arrive in the checked description, a fault refuses the whole of it."""

    def test_fields_are_part_of_the_manifest(self) -> None:
        manifest = parsed(
            category="news_money",
            content_languages=["de", "ar"],
            coverage=COVERAGE,
            source_countries=["DE"],
        )
        self.assertEqual(manifest.category, "news_money")
        self.assertEqual(manifest.content_languages, ("de", "ar"))
        self.assertEqual(manifest.coverage, COVERAGE)
        self.assertEqual(manifest.source_countries, ("DE",))

    def test_a_plugin_without_them_loads_as_before(self) -> None:
        manifest = parsed()
        self.assertEqual(manifest.category, "other")
        self.assertEqual((manifest.content_languages, manifest.source_countries), ((), ()))
        self.assertEqual(manifest.coverage, {})

    def test_a_fault_is_a_fault_of_the_description(self) -> None:
        with self.assertRaises(ManifestError) as caught:
            parsed(category="games")
        self.assertIn("category must be one of", str(caught.exception))
        with self.assertRaises(ManifestError):
            parsed(content_languages=["de", "de"])


if __name__ == "__main__":
    unittest.main()
