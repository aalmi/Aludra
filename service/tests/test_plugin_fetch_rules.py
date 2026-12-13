"""When a data part is called without a regular interval, and what its request says besides.

The rules are in docs/plugins.md. What happens without a way into the
network is in test_plugin_offline.py, the live mode in test_plugin_live.py.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from service.frame_service.plugins.worker import NEVER
from service.frame_service.supervisor import Supervisor
from service.tests.plugin_support import (
    CONTROLLED,
    FAILING,
    GOOD,
    HEALTHY,
    SETTINGS,
    JournalCase,
    ManagerRig,
    WorkerRig,
    inputs,
    set_answer,
    write_plugin,
)
from tests.lib.waiting import wait_until

# A data part that reads a table lying beside it and says where it runs.
READING = """
    import pathlib

    def fetch(request):
        table = pathlib.Path(request["plugin_dir"]) / "table.txt"
        here = str(pathlib.Path.cwd())
        return {"data": {"table": table.read_text(encoding="utf-8"), "here": here}}
"""
# A search that answers with what its request says about the surroundings.
TELLING = (
    "def search(request):\n"
    "    found = [request['plugin_dir'], request['online'], request['allowed']]\n"
    "    return {'results': [{'value': 'x', 'label': repr(found)}]}\n"
)


class WithoutInterval(JournalCase):
    """A data part without `interval_s` runs when there is a reason, never by the clock."""

    def test_it_runs_at_the_start_on_changed_inputs_and_when_it_names_a_time(self) -> None:
        rig = WorkerRig(self, interval_s=None)
        self.assertEqual((rig.step(GOOD), rig.worker.state.status), (NEVER, "ok"))
        rig.ahead += 30 * 86400
        self.assertEqual((rig.step(), rig.fetches), (NEVER, 1), "a month later: still not due")
        rig.inputs = inputs("second")
        self.near(rig.step({**GOOD, "next_s": 900}), 900)
        self.assertEqual(rig.fetches, 2)
        rig.ahead += 899
        self.assertEqual((rig.step() <= 1, rig.fetches), (True, 2))
        rig.ahead += 2
        self.assertEqual((rig.step(GOOD), rig.fetches), (NEVER, 3))

    def test_failures_and_incomplete_data_are_still_repeated_with_growing_pauses(self) -> None:
        rig = WorkerRig(self, interval_s=None, retry_base_s=20)
        for pause in (20, 40):
            self.near(rig.step(FAILING, due=True), pause)
        self.near(rig.step({**GOOD, "incomplete": True}, due=True), 80)
        self.assertEqual(rig.step(GOOD, due=True), NEVER)
        self.assertEqual(rig.step({"setup": "Enter the key."}, due=True), NEVER)

    def test_the_thread_of_the_worker_waits_without_end_and_wakes_when_asked(self) -> None:
        rig = WorkerRig(self, interval_s=None)
        set_answer(rig.directory, GOOD)
        Supervisor().start("plugin probe", rig.worker.run)
        self.assertTrue(wait_until(lambda: rig.fetches == 1))
        time.sleep(0.5)  # a loop that did not wait would have fetched many times by now
        self.assertEqual(rig.fetches, 1)
        rig.inputs = inputs("second")
        rig.worker.wake()
        self.assertTrue(wait_until(lambda: rig.fetches == 2))
        rig.inputs = inputs("second", enabled=False)
        rig.worker.wake()

    def test_a_data_part_with_an_interval_still_follows_it(self) -> None:
        rig = WorkerRig(self, interval_s=600)
        self.near(rig.step(GOOD), 600)
        rig.ahead += 601
        rig.step()
        self.assertEqual(rig.fetches, 2)


class Surroundings(JournalCase):
    """What the request says about the plugin folder, the network and the permissions."""

    def test_file_beside_the_source_is_read_in_the_real_starter(self) -> None:
        rig = WorkerRig(self, READING, modules={"table.txt": "one;two\n"})
        rig.step()
        data = rig.worker.state.data or {}
        self.assertEqual((rig.worker.state.status, data.get("table")), ("ok", "one;two\n"))
        self.assertNotEqual(Path(data["here"]).resolve(), rig.directory.resolve())

    def test_request_names_the_permissions_the_user_grants(self) -> None:
        rig = ManagerRig(self)
        uses = ["place", "attention", "photos"]
        set_answer(write_plugin(rig.plugins, "delta", CONTROLLED, uses=uses), GOOD)
        manager = rig.build()
        manager.configure({"delta": {"enabled": True}})
        rig.step("delta")
        self.assertEqual(rig.seen("delta")["allowed"], ["attention", "photos"])
        manager.configure({"delta": {"allow": {"attention": False}}})
        rig.step("delta")
        seen = rig.seen("delta")
        self.assertEqual((seen["allowed"], seen["changed"]), (["photos"], True))

    def test_search_gets_plugin_dir_online_and_the_permissions_too(self) -> None:
        rig = ManagerRig(self)
        described: dict[str, Any] = {"uses": ["attention"], "settings": SETTINGS}
        directory = write_plugin(rig.plugins, "delta", HEALTHY + TELLING, **described)
        manager = rig.build()
        manager.online = lambda: False
        hits = manager.search("delta", "pick", "acme")
        self.assertEqual(hits[0]["label"], repr([str(directory), False, ["attention"]]))
