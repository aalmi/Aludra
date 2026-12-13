"""tests/static/texts_shared.py against the project and against small made-up ones."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from tests.lib.temp import temp_dir
from tests.static import texts_shared


class TextsSharedTest(unittest.TestCase):
    """A project with a page and a display folder, German only."""

    def project(self, page: dict[str, Any], display: dict[str, Any]) -> Path:
        root = temp_dir(self)
        (root / "service/frame_service").mkdir(parents=True)
        (root / texts_shared.LANGUAGES).write_text(json.dumps([{"code": "de"}]), encoding="utf-8")
        for folder, content in ((texts_shared.PAGE, page), (texts_shared.DISPLAY, display)):
            (root / folder).mkdir(parents=True)
            (root / folder / "de.json").write_text(json.dumps(content), encoding="utf-8")
        return root

    def test_the_project_has_no_unexplained_difference(self) -> None:
        self.assertEqual([], texts_shared.findings())

    def test_every_exception_has_a_reason(self) -> None:
        self.assertTrue(all(why.strip() for why in texts_shared.EXCEPTIONS.values()))

    def test_equal_texts_pass(self) -> None:
        root = self.project({"a": "x", "b": {"c": ["y"]}}, {"a": "x", "b": {"c": ["y"]}, "d": "z"})
        self.assertEqual([], texts_shared.findings(root, {}))

    def test_a_key_on_one_side_only_may_differ_from_nothing(self) -> None:
        root = self.project({"a": "x"}, {"b": "y"})
        self.assertEqual([], texts_shared.findings(root, {}))

    def test_a_different_text_is_found_with_its_path(self) -> None:
        root = self.project({"b": {"c": ["y"]}}, {"b": {"c": ["z"]}})
        found = texts_shared.findings(root, {})
        self.assertEqual(1, len(found))
        self.assertIn("b.c[0]: differs", found[0])

    def test_an_exception_allows_the_difference(self) -> None:
        root = self.project({"a": "x"}, {"a": "y"})
        self.assertEqual([], texts_shared.findings(root, {"a": "different context"}))

    def test_an_exception_that_is_not_needed_is_found(self) -> None:
        root = self.project({"a": "x"}, {"a": "x"})
        found = texts_shared.findings(root, {"a": "different context"})
        self.assertIn("EXCEPTIONS[a]", found[0])

    def test_an_exception_without_a_reason_is_found(self) -> None:
        root = self.project({"a": "x"}, {"a": "y"})
        self.assertEqual(["EXCEPTIONS[a]: no reason"], texts_shared.findings(root, {"a": " "}))

    def test_meta_is_not_compared(self) -> None:
        root = self.project({"meta": {"plural": "a"}}, {"meta": {"plural": "b"}})
        self.assertEqual([], texts_shared.findings(root, {}))


if __name__ == "__main__":
    unittest.main()
