"""The place search takes what it understands of the answer and refuses what has no shape."""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

from service.frame_service import net
from service.frame_service.api_v2.places import search_places

FOUND = {"name": "Musterstadt", "admin1": "Musterland", "latitude": 50.0, "longitude": 10.0}


def app() -> Any:
    """Return the little of the service the search needs."""
    service = mock.Mock()
    service.settings.core.return_value = {"language": "de"}
    service.paths.sources.place_search = "https://places.invalid/search"
    return service


class ShapeTest(unittest.TestCase):
    """Answers of every shape."""

    def search(self, answer: Any) -> list[dict[str, Any]]:
        with mock.patch.object(net, "get_json", return_value=answer):
            return search_places(app(), "Muster")

    def test_a_usual_answer(self) -> None:
        expected = {"name": "Musterstadt", "region": "Musterland", "lat": 50.0, "lon": 10.0}
        self.assertEqual(self.search({"results": [FOUND]}), [expected])

    def test_no_match(self) -> None:
        answers: tuple[dict[str, Any], ...] = ({}, {"results": None}, {"results": []})
        for answer in answers:
            self.assertEqual(self.search(answer), [], answer)

    def test_entries_that_are_no_places_are_left_out(self) -> None:
        found = self.search({"results": ["Musterstadt", 5, None, FOUND, {"name": 7}]})
        self.assertEqual([place["name"] for place in found], ["Musterstadt", "7"])
        self.assertIsNone(found[1]["lat"])

    def test_an_answer_without_shape_is_a_failure_of_the_source(self) -> None:
        for answer in ([FOUND], "results", 5, {"results": "Musterstadt"}, {"results": {"a": 1}}):
            with self.assertRaises(ValueError, msg=repr(answer)):
                self.search(answer)


if __name__ == "__main__":
    unittest.main()
