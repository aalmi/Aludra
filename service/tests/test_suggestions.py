"""Suggestions to the slideshow: checking `suggest`, keeping it with the data, the state."""

from __future__ import annotations

import os
import unittest
from typing import Any
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.photos.library import CARD
from service.frame_service.plugins.results import ResultError, check_fetch
from service.tests import photo_samples as samples
from service.tests.plugin_support import (
    CONTROLLED,
    FAILING,
    JournalCase,
    WorkerRig,
    inputs,
    set_answer,
    write_plugin,
)
from tests.lib.temp import temp_dir

PHOTO = "0123456789abcdef01234567"
LINE = "Heute vor 3 Jahren"


def suggesting(*entries: Any, **more: Any) -> dict[str, Any]:
    """Return a result of `fetch` with these suggestions."""
    return {"data": {"mark": 1}, "suggest": list(entries), **more}


class CheckTest(unittest.TestCase):
    """What a data part may return as `suggest`. Anything else fails the fetch."""

    def test_good_suggestions_are_taken_in_their_order(self) -> None:
        other = "f" * 24
        result = check_fetch(
            suggesting({"photo": PHOTO, "line": LINE}, {"photo": other, "line": "x"})
        )
        self.assertEqual(
            result.suggest, ({"photo": PHOTO, "line": LINE}, {"photo": other, "line": "x"})
        )
        self.assertEqual(check_fetch({"data": {}}).suggest, ())
        self.assertEqual(check_fetch(suggesting()).suggest, ())
        self.assertEqual(check_fetch({"data": {}, "suggest": None}).suggest, ())

    def test_whitespace_of_a_line_is_collapsed_and_further_keys_are_dropped(self) -> None:
        entry = {"photo": PHOTO, "line": "  Heute  vor \N{NO-BREAK SPACE} 3 Jahren ", "weight": 5}
        self.assertEqual(check_fetch(suggesting(entry)).suggest, ({"photo": PHOTO, "line": LINE},))

    def test_limits(self) -> None:
        entry = {"photo": PHOTO, "line": "x" * 60}
        self.assertEqual(len(check_fetch(suggesting(*[entry] * 200)).suggest), 200)
        with self.assertRaisesRegex(ResultError, "at most 200"):
            check_fetch(suggesting(*[entry] * 201))
        with self.assertRaisesRegex(ResultError, "line"):
            check_fetch(suggesting({"photo": PHOTO, "line": "x" * 61}))

    def test_anything_else_is_a_failed_fetch(self) -> None:
        wrong: list[Any] = [
            "all",
            {"photo": PHOTO, "line": LINE},
            [PHOTO],
            [{"photo": PHOTO}],
            [{"line": LINE}],
            [{"photo": PHOTO, "line": ""}],
            [{"photo": PHOTO, "line": "   "}],
            [{"photo": PHOTO, "line": 3}],
            [{"photo": PHOTO, "line": "two\nlines"}],
            [{"photo": PHOTO, "line": "bell\x07"}],
            [{"photo": PHOTO.upper(), "line": LINE}],
            [{"photo": PHOTO[:23], "line": LINE}],
            [{"photo": "../../etc/passwd/0123456", "line": LINE}],
            [{"photo": 5, "line": LINE}],
        ]
        for suggest in wrong:
            with self.assertRaises(ResultError, msg=suggest):
                check_fetch({"data": {}, "suggest": suggest})

    def test_setup_has_no_suggestions(self) -> None:
        result = check_fetch(
            {"setup": "Enter the key.", "suggest": [{"photo": PHOTO, "line": LINE}]}
        )
        self.assertEqual(result.suggest, ())


class WorkerTest(JournalCase):
    """The suggestions of the last good result live and die with its data."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = WorkerRig(self)
        self.rig.step(suggesting({"photo": PHOTO, "line": LINE}))

    def suggest(self) -> tuple[dict[str, str], ...]:
        return self.rig.worker.state.suggest

    def test_kept_with_the_data_and_while_it_is_stale(self) -> None:
        self.assertEqual(self.suggest(), ({"photo": PHOTO, "line": LINE},))
        self.rig.step(FAILING, due=True)
        self.assertEqual((self.rig.worker.state.status, len(self.suggest())), ("stale", 1))

    def test_every_result_names_its_suggestions_anew(self) -> None:
        self.rig.step({"data": {"mark": 2}}, due=True)
        self.assertEqual((self.rig.worker.state.status, self.suggest()), ("ok", ()))

    def test_bad_suggestions_fail_the_fetch(self) -> None:
        self.rig.step(suggesting({"photo": "nothing", "line": LINE}), due=True)
        self.assertEqual((self.rig.worker.state.status, len(self.suggest())), ("stale", 1))
        self.assertIn("plugin probe: RuntimeError: suggest", self.journal.getvalue())

    def test_gone_with_the_data(self) -> None:
        for end in ("setup", "empty", "off"):
            with self.subTest(end):
                self.rig.inputs = inputs("first")
                self.rig.step(suggesting({"photo": PHOTO, "line": LINE}), due=True)
                self.assertEqual(len(self.suggest()), 1)
                if end == "setup":
                    self.rig.step({"setup": "Enter the key."}, due=True)
                elif end == "empty":
                    self.rig.inputs = inputs("second")
                    self.rig.step(FAILING)
                else:
                    self.rig.inputs = inputs("first", enabled=False)
                    self.rig.step()
                self.assertEqual((self.rig.worker.state.data, self.suggest()), (None, ()))


class StateTest(JournalCase):
    """`slideshow.suggestions` of the state: who is heard, in which order, which photos count."""

    def setUp(self) -> None:
        super().setUp()
        root = temp_dir(self)
        self.plugins = root / "plugins"
        for name in ("memories", "trips", "silent"):
            uses = [] if name == "silent" else ["slideshow"]
            write_plugin(self.plugins, name, CONTROLLED, uses=uses)
        with mock.patch.dict(
            os.environ, {"ALUDRA_TEST": str(root), "ALUDRA_PLUGINS": str(self.plugins)}
        ):
            self.app = App(Paths.from_environment())
        card = self.app.paths.card
        card.mkdir(parents=True)
        for name in ("a.jpg", "b.jpg", "c.jpg"):
            (card / name).write_bytes(samples.jpeg_file())
        library = self.app.photos.library
        self.ids = [
            library.photo_id((CARD, str(card / name))) for name in ("a.jpg", "b.jpg", "c.jpg")
        ]
        on = {"enabled": True}
        self.app.plugins.configure({"memories": on, "trips": on, "silent": on})

    def fetch(self, name: str, *entries: dict[str, str], **more: Any) -> None:
        """Let a plugin suggest these photos now."""
        set_answer(self.plugins / name, suggesting(*entries, **more))
        worker = self.app.plugins._workers[name]
        worker._pace._next = 0.0
        worker.step()

    def suggestions(self) -> list[dict[str, str]]:
        found: list[dict[str, str]] = self.app.state.current()["slideshow"]["suggestions"]
        return found

    def test_empty_without_suggestions(self) -> None:
        self.assertEqual(self.suggestions(), [])

    def test_in_the_order_of_the_plugins_with_their_names(self) -> None:
        first, second, third = self.ids
        self.fetch("trips", {"photo": third, "line": "Rom"})
        self.fetch("memories", {"photo": second, "line": LINE}, {"photo": first, "line": LINE})
        self.assertEqual(
            self.suggestions(),
            [
                {"photo": second, "line": LINE, "plugin": "memories"},
                {"photo": first, "line": LINE, "plugin": "memories"},
                {"photo": third, "line": "Rom", "plugin": "trips"},
            ],
        )
        self.app.plugins.configure({"trips": {"position": 0}})
        self.assertEqual(self.suggestions()[0]["plugin"], "trips")

    def test_part_of_the_revision(self) -> None:
        before = self.app.state.current()["revision"]
        self.fetch("memories", {"photo": self.ids[0], "line": LINE})
        self.assertGreater(self.app.state.current()["revision"], before)

    def test_only_photos_of_the_library_and_under_their_current_id(self) -> None:
        first = self.ids[0]
        older = first[:16] + "00000000"  # the id the photo had before its file changed
        self.fetch(
            "memories",
            {"photo": "f" * 24, "line": "unknown"},
            {"photo": older, "line": "changed"},
            {"photo": first, "line": "there"},
        )
        self.assertEqual(
            [(entry["photo"], entry["line"]) for entry in self.suggestions()],
            [(first, "changed"), (first, "there")],
        )
        (self.app.paths.card / "a.jpg").unlink()
        self.assertEqual(self.suggestions(), [], "a photo that went is dropped")
        self.assertNotIn("suggested photo", self.journal.getvalue())

    def test_plugin_that_does_not_name_the_slideshow_is_not_heard(self) -> None:
        self.fetch("silent", {"photo": self.ids[0], "line": LINE})
        self.assertEqual(self.app.plugins.view("silent").state.status, "ok")
        self.assertEqual(self.suggestions(), [])

    def test_permission_taken_away_and_plugin_switched_off_end_them_at_once(self) -> None:
        self.fetch("memories", {"photo": self.ids[0], "line": LINE})
        self.assertEqual(len(self.suggestions()), 1)
        self.app.plugins.configure({"memories": {"allow": {"slideshow": False}}})
        self.assertEqual(self.suggestions(), [])
        self.app.plugins.configure({"memories": {"allow": {"slideshow": True}}})
        self.assertEqual(len(self.suggestions()), 1, "given back: there again without a fetch")
        self.app.plugins.configure({"memories": {"enabled": False}})
        self.assertEqual(self.suggestions(), [])

    def test_kept_while_stale(self) -> None:
        self.fetch("memories", {"photo": self.ids[0], "line": LINE})
        set_answer(self.plugins / "memories", FAILING)
        worker = self.app.plugins._workers["memories"]
        worker._pace._next = 0.0
        worker.step()
        self.assertEqual(self.app.plugins.view("memories").state.status, "stale")
        self.assertEqual(len(self.suggestions()), 1)

    def test_at_most_200_in_all(self) -> None:
        entry = {"photo": self.ids[0], "line": LINE}
        self.fetch("memories", *[entry] * 150)
        self.fetch("trips", *[{"photo": self.ids[1], "line": "Rom"}] * 150)
        found = self.suggestions()
        self.assertEqual(len(found), 200)
        self.assertEqual([entry["plugin"] for entry in found].count("trips"), 50)
