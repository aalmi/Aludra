"""The search of the setting `sources`: which sources are suggested, in which order."""

from __future__ import annotations

import unittest
from typing import Any

from plugins.news import catalog, suggestions


def search(query: str = "", country: Any = None, language: Any = None) -> list[dict[str, str]]:
    """Return the suggestions for a query in the context of a frame."""
    context = {"country": country, "language": language}
    request = {"key": "sources", "query": query, "settings": {}, "context": context}
    results: list[dict[str, str]] = suggestions.search(request)["results"]
    return results


class SuggestionsTest(unittest.TestCase):
    """What a user sees while choosing sources."""

    def test_browsing_suggests_every_source_once(self) -> None:
        values = [hit["value"] for hit in search(country="DE", language="de")]
        self.assertEqual(sorted(values), sorted(source.id for source in catalog.sources()))
        self.assertLessEqual(len(values), suggestions.RESULTS_MAX)

    def test_the_country_comes_first_then_the_language(self) -> None:
        values = [hit["value"] for hit in search(country="XX", language="ar")]
        arabic = [source.id for source in catalog.sources() if source.language == "ar"]
        self.assertEqual(values[: len(arabic)], arabic)
        german_frame = [hit["value"] for hit in search(country="DE", language="ar")]
        self.assertEqual(german_frame[0], "tagesschau-headlines")

    def test_an_empty_context_keeps_the_catalog_order_in_english(self) -> None:
        request: dict[str, Any] = {"key": "sources", "query": "", "settings": {}, "context": None}
        hits = suggestions.search(request)["results"]
        self.assertEqual([hit["value"] for hit in hits], [s.id for s in catalog.sources()])
        self.assertEqual(hits[0]["label"], "tagesschau, Headlines")

    def test_a_language_without_texts_falls_back_to_english(self) -> None:
        self.assertEqual(search("heise", language="nl"), search("heise", language="en"))

    def test_the_query_matches_operator_section_and_site_without_case(self) -> None:
        self.assertEqual([hit["value"] for hit in search("HEISE")], ["heise-tech"])
        regional = [hit["value"] for hit in search("bayern", language="de")]
        self.assertEqual(regional, ["tagesschau-regional-by"])
        self.assertEqual([hit["value"] for hit in search("bbc.com")], ["bbc-arabic"])
        self.assertEqual(search("kein solcher sender"), [])

    def test_the_query_matches_the_name_of_the_language(self) -> None:
        italian = {source.id for source in catalog.sources() if source.language == "it"}
        self.assertEqual({hit["value"] for hit in search("italienisch", language="de")}, italian)
        self.assertEqual({hit["value"] for hit in search("Italian", language="en")}, italian)

    def test_browsing_never_leaves_a_source_out(self) -> None:
        # The service takes at most RESULTS_MAX results: a larger catalog needs another way.
        self.assertLessEqual(len(catalog.sources()), suggestions.RESULTS_MAX)

    def test_a_hit_names_section_language_and_terms(self) -> None:
        bbc = catalog.by_id()["bbc-arabic"]
        (hit,) = search("bbc", language="de")
        self.assertEqual(hit["label"], f"{bbc.operator.name}, Schlagzeilen")
        self.assertEqual(hit["note"], f"Arabisch. {bbc.operator.note['de']}")
        (arabic,) = search("bbc", language="ar")
        self.assertIn("،", arabic["label"])

    def test_every_hit_fits_the_rules_of_the_service(self) -> None:
        for language in catalog.LANGUAGES:
            for hit in search(language=language):
                self.assertEqual(set(hit), {"value", "label", "note"})
                self.assertTrue(all(isinstance(text, str) and text for text in hit.values()))

    def test_another_setting_has_no_search(self) -> None:
        with self.assertRaises(ValueError):
            suggestions.search({"key": "category", "query": "", "settings": {}, "context": {}})
