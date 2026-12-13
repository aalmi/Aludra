"""A `search` setting with suggestions (`browse`) and hits with a second line (`note`).

Checked in the description, in what the data part answers and over HTTP: with `browse` an
empty query goes to the data part, without it everything stays as it was.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any

from service.frame_service.plugins.manifest import ManifestError
from service.frame_service.plugins.results import ResultError, check_search
from service.tests.api_support import ApiCase
from service.tests.plugin_support import parsed, spec, write_plugin
from tests.lib.stack import ServiceStack

# The data part names the query it got, so a test sees whether it was asked at all.
SOURCE = """
    def fetch(request):
        return {"data": {}}

    def search(request):
        query = request["query"]
        return {"results": [{"value": "v-" + query, "label": "asked: " + query, "note": "Zweite"}]}
"""
SETTINGS: list[dict[str, Any]] = [
    {"key": "sources", "type": "search", "max": 3, "browse": True},
    {"key": "street", "type": "search"},
]
PATH = "/api/v2/plugins/browsing"


class BrowseInTheDescription(unittest.TestCase):
    """`browse` is optional, true or false, and only for a search."""

    def test_a_search_may_browse(self) -> None:
        self.assertIs(spec("search", browse=True).browse, True)
        self.assertIs(spec("search", browse=False).browse, False)

    def test_without_it_nothing_is_suggested(self) -> None:
        for kind in ("search", "text", "place"):
            self.assertIs(spec(kind).browse, False, kind)

    def test_wrong_values_are_refused_with_a_sentence(self) -> None:
        bad: list[tuple[str, Any, str]] = [
            ("search", "yes", "browse must be true or false"),
            ("search", 1, "browse must be true or false"),
            ("text", True, "browse is only for a search"),
            ("place", True, "browse is only for a search"),
        ]
        for kind, value, said in bad:
            with self.assertRaisesRegex(ManifestError, f"setting k: {said}", msg=kind):
                spec(kind, browse=value)

    def test_a_field_of_a_list_does_not_browse(self) -> None:
        field = {"key": "name", "type": "text", "browse": True}
        with self.assertRaisesRegex(ManifestError, "field name: browse is only for a search"):
            parsed(settings=[{"key": "k", "type": "list", "max": 2, "fields": [field]}])


class ShownValueInTheDescription(unittest.TestCase):
    """`show_value` is optional, true or false, and only for a search."""

    def test_a_search_may_show_its_value(self) -> None:
        self.assertIs(spec("search", show_value=True).show_value, True)
        self.assertIs(spec("search").show_value, False)

    def test_wrong_values_are_refused_with_a_sentence(self) -> None:
        bad: list[tuple[str, Any, str]] = [
            ("search", "yes", "show_value must be true or false"),
            ("text", True, "show_value is only for a search"),
            ("place", True, "show_value is only for a search"),
        ]
        for kind, value, said in bad:
            with self.assertRaisesRegex(ManifestError, f"setting k: {said}", msg=kind):
                spec(kind, show_value=value)


class NoteOfAHit(unittest.TestCase):
    """A hit may carry a short second line, `note`, as text."""

    def test_note_is_kept_in_one_line(self) -> None:
        raw = [{"value": "a", "label": "A", "note": " Deutsch,\n nur  privat "}]
        hits, _ = check_search({"results": raw})
        self.assertEqual(hits, [{"value": "a", "label": "A", "note": "Deutsch, nur privat"}])

    def test_long_note_is_cut(self) -> None:
        hits, _ = check_search({"results": [{"value": "a", "note": "n" * 300}]})
        self.assertEqual(hits[0]["note"], "n" * 200)

    def test_without_a_note_the_hit_has_none(self) -> None:
        for note in (None, "", "   "):
            hits, _ = check_search({"results": [{"value": "a", "label": "A", "note": note}]})
            self.assertEqual(hits, [{"value": "a", "label": "A"}], repr(note))

    def test_a_note_that_is_no_text_is_refused(self) -> None:
        for note in (5, True, ["a"], {"de": "a"}):
            with self.assertRaisesRegex(ResultError, "note of a search result", msg=repr(note)):
                check_search({"results": [{"value": "a", "note": note}]})


def _add_plugin(data_dir: Path) -> None:
    write_plugin(data_dir / "data/plugins", "browsing", SOURCE, settings=SETTINGS)


class BrowseRouteTest(ApiCase):
    """A plugin of the user with one search that browses and one that does not."""

    @classmethod
    def setUpClass(cls) -> None:
        """Start the service with the plugin `browsing` among the plugins of the user."""
        cls.stack = ServiceStack(environment=cls.environment, prepare=_add_plugin)
        cls.addClassCleanup(cls._stop)
        cls.client = cls.stack.client

    def results(self, query: str) -> Any:
        status, answer, _ = self.get(f"{PATH}/search?{query}")
        self.assertEqual(status, 200, query)
        return answer["results"]

    def test_description_says_which_search_browses(self) -> None:
        status, described, _ = self.get(f"{PATH}/describe")
        self.assertEqual(status, 200)
        browse = {entry["key"]: entry["browse"] for entry in described["settings"]}
        self.assertEqual(browse, {"sources": True, "street": False})

    def test_empty_query_asks_the_data_part_for_suggestions(self) -> None:
        expected = [{"value": "v-", "label": "asked: ", "note": "Zweite"}]
        self.assertEqual(self.results("key=sources&q="), expected)
        self.assertEqual(self.results("key=sources&q=%20%20"), expected, "only spaces: empty")
        self.assertEqual(self.results("key=sources"), expected, "no q at all: empty")

    def test_typed_query_with_browse_is_asked_as_before(self) -> None:
        self.assertEqual(self.results("key=sources&q=a"), [], "one letter is too short")
        hits = self.results("key=sources&q=nord")
        self.assertEqual(hits, [{"value": "v-nord", "label": "asked: nord", "note": "Zweite"}])

    def test_without_browse_an_empty_query_finds_nothing(self) -> None:
        self.assertEqual(self.results("key=street&q="), [])
        self.assertEqual(self.results("key=nothing&q="), [], "unknown key: as before")
        self.assertEqual(self.results("key=street&q=ab")[0]["value"], "v-ab")

    def test_empty_query_of_a_plugin_that_is_not_there_finds_nothing(self) -> None:
        status, answer, _ = self.get("/api/v2/plugins/nothing/search?key=sources&q=")
        self.assertEqual((status, answer), (200, {"results": []}))
