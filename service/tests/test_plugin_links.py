"""Links to what a plugin shows: checking `links`, keeping them with the data, the state."""

from __future__ import annotations

import os
import unittest
from typing import Any
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.plugins.results import ResultError, check_fetch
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

ADDRESS = "https://nachrichten.example/meldung.html"
LINK = {"title": "Eine erfundene Überschrift", "source": "Beispiel", "url": ADDRESS}
CHECKED = {**LINK, "language": None, "time": None, "until": None}


def linking(*entries: Any, **more: Any) -> dict[str, Any]:
    """Return a result of `fetch` with these links."""
    return {"data": {"mark": 1}, "links": list(entries), **more}


class CheckTest(unittest.TestCase):
    """What a data part may return as `links`. Anything else fails the fetch."""

    def test_good_links_are_taken_in_their_order(self) -> None:
        full = {**LINK, "language": "ar", "time": 1795599000, "until": 1795606900}
        self.assertEqual(check_fetch(linking(LINK, full)).links, (CHECKED, full))
        self.assertEqual(check_fetch(linking()).links, ())

    def test_none_offered_is_none_not_an_empty_list(self) -> None:
        self.assertIsNone(check_fetch({"data": {}}).links)
        self.assertIsNone(check_fetch({"data": {}, "links": None}).links)
        self.assertIsNone(check_fetch({"setup": "Choose a source.", "links": [LINK]}).links)

    def test_texts_are_tidied_and_cut_further_keys_dropped(self) -> None:
        entry = {**LINK, "title": " Zwei\n Zeilen\x07 ", "source": "s" * 90, "image": "x"}
        checked = check_fetch(linking(entry)).links
        self.assertEqual(checked, ({**CHECKED, "title": "Zwei Zeilen", "source": "s" * 80},))
        long_title = check_fetch(linking({**LINK, "title": "t" * 300})).links
        self.assertEqual(len((long_title or ({},))[0]["title"]), 200)

    def test_limits(self) -> None:
        self.assertEqual(len(check_fetch(linking(*[LINK] * 50)).links or ()), 50)
        with self.assertRaisesRegex(ResultError, "at most 50"):
            check_fetch(linking(*[LINK] * 51))
        longest = "https://n.example/" + "a" * 482
        self.assertEqual(len(longest), 500)
        self.assertEqual(len(check_fetch(linking({**LINK, "url": longest})).links or ()), 1)
        with self.assertRaisesRegex(ResultError, "url"):
            check_fetch(linking({**LINK, "url": longest + "a"}))

    def test_anything_else_is_a_failed_fetch(self) -> None:
        wrong: list[Any] = [
            "all",
            LINK,
            [ADDRESS],
            [{**LINK, "url": "http://nachrichten.example/meldung.html"}],
            [{**LINK, "url": "javascript:alert(1)"}],
            [{**LINK, "url": "//nachrichten.example/"}],
            [{**LINK, "url": "https://nachrichten.example/a b"}],
            [{**LINK, "url": "https://nachrichten.example/\x00"}],
            [{**LINK, "url": None}],
            [{**LINK, "title": ""}],
            [{**LINK, "title": " \n "}],
            [{**LINK, "title": 3}],
            [{**LINK, "source": None}],
            [{**LINK, "language": "deu"}],
            [{**LINK, "language": "DE"}],
            [{**LINK, "time": "today"}],
            [{**LINK, "time": True}],
            [{**LINK, "until": -1}],
            [{**LINK, "until": 1.5}],
        ]
        for links in wrong:
            with self.assertRaises(ResultError, msg=links):
                check_fetch({"data": {}, "links": links})


class WorkerTest(JournalCase):
    """The links of the last good result live and die with its data."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = WorkerRig(self)
        self.rig.step(linking(LINK))

    def links(self) -> tuple[dict[str, Any], ...] | None:
        return self.rig.worker.state.links

    def test_kept_with_the_data_and_while_it_is_stale(self) -> None:
        self.assertEqual(self.links(), (CHECKED,))
        self.rig.step(FAILING, due=True)
        self.assertEqual((self.rig.worker.state.status, self.links()), ("stale", (CHECKED,)))

    def test_every_result_names_its_links_anew(self) -> None:
        self.rig.step({"data": {"mark": 2}}, due=True)
        self.assertEqual((self.rig.worker.state.status, self.links()), ("ok", None))

    def test_bad_links_fail_the_fetch(self) -> None:
        self.rig.step(linking({**LINK, "url": "http://x.example/"}), due=True)
        self.assertEqual((self.rig.worker.state.status, self.links()), ("stale", (CHECKED,)))
        self.assertIn("plugin probe: RuntimeError: links", self.journal.getvalue())

    def test_gone_with_the_data(self) -> None:
        self.rig.step({"setup": "Choose a source."}, due=True)
        self.assertEqual((self.rig.worker.state.data, self.links()), (None, None))
        self.rig.inputs = inputs("first")
        self.rig.step(linking(LINK), due=True)
        self.rig.inputs = inputs("second")
        self.rig.step(FAILING)
        self.assertEqual((self.rig.worker.state.status, self.links()), ("empty", None))


class StateTest(JournalCase):
    """`links` of a plugin in the state: a list while it is on, null otherwise."""

    def setUp(self) -> None:
        super().setUp()
        root = temp_dir(self)
        self.plugins = root / "plugins"
        write_plugin(self.plugins, "headlines", CONTROLLED)
        with mock.patch.dict(
            os.environ, {"ALUDRA_TEST": str(root), "ALUDRA_PLUGINS": str(self.plugins)}
        ):
            self.app = App(Paths.from_environment())
        self.app.plugins.configure({"headlines": {"enabled": True}})

    def fetch(self, answer: dict[str, Any]) -> None:
        set_answer(self.plugins / "headlines", answer)
        worker = self.app.plugins._workers["headlines"]
        worker._pace._next = 0.0
        worker.step()

    def entry(self) -> dict[str, Any]:
        plugins = self.app.state.current()["plugins"]
        found: dict[str, Any] = next(entry for entry in plugins if entry["id"] == "headlines")
        return found

    def test_null_until_the_data_part_offers_links(self) -> None:
        self.assertIsNone(self.entry()["links"])
        self.fetch({"data": {"mark": 1}})
        self.assertIsNone(self.entry()["links"])

    def test_a_list_while_on_even_an_empty_one(self) -> None:
        self.fetch(linking())
        self.assertEqual(self.entry()["links"], [])
        self.fetch(linking(LINK))
        self.assertEqual(self.entry()["links"], [CHECKED])

    def test_null_when_switched_off(self) -> None:
        self.fetch(linking(LINK))
        self.app.plugins.configure({"headlines": {"enabled": False}})
        self.assertIsNone(self.entry()["links"])


if __name__ == "__main__":
    unittest.main()
