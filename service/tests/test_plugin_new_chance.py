"""A plugin with status `error` that the user switches off and on again gets a new chance."""

from __future__ import annotations

import textwrap

from service.frame_service.api_v2.plugin_entry import plugin_entry
from service.frame_service.plugins.worker import PluginState
from service.tests.plugin_support import (
    BROKEN,
    CONTROLLED,
    GOOD,
    JournalCase,
    ManagerRig,
    WorkerRig,
    inputs,
    set_answer,
    write_plugin,
)

# The context of a frame in Germany, speaking German, its place unknown.
FRAME = {"language": "de", "country": "DE", "place": None}


class DataPart(JournalCase):
    """A data part that did not load is loaded anew after off and on."""

    def off_and_on(self, rig: WorkerRig) -> None:
        rig.inputs = inputs("first", enabled=False)
        rig.step()
        self.assertEqual(rig.worker.state, PluginState("empty"))
        rig.inputs = inputs("first")
        rig.ahead += 3600  # past the gap between two starts and the pause after a failure

    def test_still_broken_it_is_an_error_with_its_reason_again(self) -> None:
        rig = WorkerRig(self, BROKEN["syntax"])
        rig.step()
        self.assertEqual(rig.worker.state.status, "error")
        self.off_and_on(rig)
        rig.step()
        state = rig.worker.state
        self.assertEqual((state.status, rig.fetches), ("error", 2), "not a silent `empty`")
        self.assertIn("SyntaxError", state.message or "")

    def test_loadable_by_now_it_brings_its_data(self) -> None:
        rig = WorkerRig(self, BROKEN["syntax"])
        rig.step()
        (rig.directory / "source.py").write_text(textwrap.dedent(CONTROLLED), encoding="utf-8")
        rig.step(GOOD, due=True)
        self.assertEqual((rig.worker.state.status, rig.fetches), ("error", 1), "only off and on")
        self.off_and_on(rig)
        rig.step()
        self.assertEqual((rig.worker.state.status, rig.fetches), ("ok", 2))


class Fault(JournalCase):
    """The state names the part at fault, so a surface can say it in its own language."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = ManagerRig(self)
        set_answer(write_plugin(self.rig.plugins, "good", CONTROLLED), GOOD)
        write_plugin(self.rig.plugins, "syntax", BROKEN["syntax"])
        write_plugin(self.rig.plugins, "faulty", api=99)
        self.manager = self.rig.build()
        self.manager.configure({name: {"enabled": True} for name in ("good", "syntax")})
        for name in ("good", "syntax"):
            self.rig.step(name)

    def faults(self) -> dict[str, tuple[str, str | None]]:
        entries = [plugin_entry(view, FRAME) for view in self.manager.views()]
        return {entry["id"]: (entry["status"], entry["fault"]) for entry in entries}

    def test_description_data_part_and_display_part(self) -> None:
        expected = {"good": ("ok", None), "syntax": ("error", "data")}
        self.assertEqual(self.faults(), {**expected, "faulty": ("error", "description")})
        self.manager.note_display_failure("good", "blocked")
        self.assertEqual(self.faults()["good"], ("error", "display"))

    def test_off_and_on_clears_the_fault_of_the_display_and_tries_the_data_part_again(self) -> None:
        self.manager.note_display_failure("good", "load")
        for name in ("good", "syntax"):
            self.manager.configure({name: {"enabled": False}})
            self.rig.step(name)
        self.assertEqual({fault for _, fault in self.faults().values()}, {None, "description"})
        for name in ("good", "syntax"):
            self.manager.configure({name: {"enabled": True}})
            self.manager._workers[name]._started = None  # as if the gap between starts were over
            self.rig.step(name)
        expected = {"good": ("ok", None), "syntax": ("error", "data")}
        self.assertEqual(self.faults(), {**expected, "faulty": ("error", "description")})
        self.assertEqual(len(self.rig.executor.jobs), 4, "both data parts ran a second time")
