"""Plugin workers without a way into the network: they wait, quietly."""

from __future__ import annotations

from typing import Any

from service.frame_service.plugins.worker import PluginState
from service.tests.plugin_support import (
    CONTROLLED,
    FAILING,
    GOOD,
    JournalCase,
    ManagerRig,
    WorkerRig,
    inputs,
    set_answer,
    write_plugin,
)


class Offline(JournalCase):
    """Right after switching on there is no network yet: that is no error."""

    def test_without_network_nothing_is_tried_and_nothing_reported(self) -> None:
        rig = WorkerRig(self, network=["example.org"])
        rig.online = False
        self.near(rig.step(GOOD), 20)
        self.assertEqual((rig.fetches, rig.worker.state), (0, PluginState("empty")))
        self.near(rig.step(due=True), 20)
        self.near(rig.step(due=True), 20)  # waiting costs nothing: the pause does not grow
        self.assertEqual((rig.fetches, rig.news, self.journal.getvalue()), (0, 0, ""))
        rig.online = True
        rig.step()
        self.assertEqual(rig.fetches, 0, "not before the pause is over or the network is announced")
        rig.worker.retry()
        rig.step()
        self.assertEqual((rig.fetches, rig.worker.state.status), (1, "ok"))

    def test_network_lost_later_shows_the_data_as_stale_without_a_report(self) -> None:
        rig = WorkerRig(self, network=["example.org"])
        rig.step(GOOD)
        good = rig.worker.state
        rig.online = False
        rig.step(due=True)
        rig.step(due=True)
        self.assertEqual(rig.worker.state, PluginState("stale", good.data, good.updated))
        self.assertEqual((rig.fetches, rig.news, self.journal.getvalue()), (1, 2, ""))
        rig.inputs = inputs("second")
        rig.step()
        self.assertEqual(rig.worker.state, PluginState("empty"), "data of other settings")
        rig.online = True
        rig.worker.retry()
        rig.step()
        self.assertEqual((rig.fetches, rig.worker.state.status), (2, "ok"))

    def test_failure_with_network_is_still_reported(self) -> None:
        rig = WorkerRig(self, network=["example.org"])
        rig.step(FAILING)
        self.assertEqual(rig.fetches, 1)
        self.assertIn(
            "plugin probe: RuntimeError: RuntimeError: source down", self.journal.getvalue()
        )

    def test_plugin_that_needs_no_network_fetches_without_one(self) -> None:
        rig = WorkerRig(self)
        rig.online = False
        rig.step(GOOD)
        self.assertEqual((rig.fetches, rig.worker.state.status), (1, "ok"))
        self.assertIs((rig.worker.state.data or {})["seen"]["online"], False)


class NetworkOptional(JournalCase):
    """A data part that only partly needs the network is called without it and told so."""

    def test_it_is_called_without_network_and_reads_that_from_the_request(self) -> None:
        rig = WorkerRig(self, network=["example.org"], network_optional=True, interval_s=600)
        rig.online = False
        self.near(rig.step({**GOOD, "incomplete": True}), 20)
        seen = (rig.worker.state.data or {})["seen"]
        self.assertEqual((rig.fetches, rig.worker.state.status, seen["online"]), (1, "ok", False))
        self.assertEqual(self.journal.getvalue(), "")

    def test_what_it_left_out_is_fetched_as_soon_as_the_network_is_back(self) -> None:
        rig = WorkerRig(self, network=["example.org"], network_optional=True, interval_s=600)
        rig.online = False
        rig.step({**GOOD, "incomplete": True})
        rig.step()
        self.assertEqual(rig.fetches, 1, "not before the pause is over or the network is announced")
        rig.online = True
        rig.worker.retry()
        self.near(rig.step(GOOD), 600)
        seen = (rig.worker.state.data or {})["seen"]
        self.assertEqual((rig.fetches, seen["online"]), (2, True))
        rig.worker.retry()
        rig.step()
        self.assertEqual(rig.fetches, 2, "complete data are not fetched again")

    def test_the_manager_repeats_it_when_the_network_is_restored(self) -> None:
        rig = ManagerRig(self)
        described: dict[str, Any] = {"network": ["example.org"], "network_optional": True}
        directory = write_plugin(rig.plugins, "partly", CONTROLLED, **described)
        set_answer(directory, {**GOOD, "incomplete": True})
        manager = rig.build()
        manager.online = lambda: False
        manager.configure({"partly": {"enabled": True}})
        rig.step("partly")
        self.assertIs(rig.seen("partly")["online"], False)
        manager.online = lambda: True
        manager.network_restored()
        rig.step("partly")
        self.assertEqual((len(rig.executor.jobs), rig.seen("partly")["online"]), (2, True))
