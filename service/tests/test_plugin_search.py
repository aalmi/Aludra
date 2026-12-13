"""Searches of plugins: at most two run at once, each one a process of its own."""

from __future__ import annotations

import threading
from typing import Any

from service.frame_service.plugins.errors import SearchBusyError
from service.frame_service.plugins.executor import Job, Outcome
from service.frame_service.plugins.manager import SEARCHES_AT_ONCE
from service.tests.plugin_support import SETTINGS, JournalCase, ManagerRig, write_plugin

FOUND = """
    def fetch(request):
        return {"data": {}}

    def search(request):
        return {"results": [{"value": "x", "label": "X"}]}
"""


class SearchLimit(JournalCase):
    """A third search while two run is refused at once. Afterwards searching works again."""

    def test_at_most_two_searches_at_once(self) -> None:
        rig = ManagerRig(self)
        write_plugin(rig.plugins, "beta", FOUND, settings=SETTINGS)
        manager = rig.build()
        release, started = threading.Event(), threading.Semaphore(0)
        real = rig.executor.run

        def slow(job: Job) -> Outcome:
            started.release()
            release.wait(10)
            return real(job)

        rig.executor.run = slow  # type: ignore[method-assign]
        results: list[Any] = []
        runs = [
            threading.Thread(target=lambda: results.append(manager.search("beta", "pick", "ab")))
            for _ in range(SEARCHES_AT_ONCE)
        ]
        for run in runs:
            run.start()
        for _ in runs:
            self.assertTrue(started.acquire(timeout=10))
        with self.assertRaises(SearchBusyError):
            manager.search("beta", "pick", "ab")
        release.set()
        for run in runs:
            run.join(10)
        self.assertEqual(results, [[{"value": "x", "label": "X"}]] * SEARCHES_AT_ONCE)
        self.assertEqual(manager.search("beta", "pick", "ab"), [{"value": "x", "label": "X"}])
