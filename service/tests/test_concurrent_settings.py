"""Several surfaces change settings at the same time: no change gets lost.

The tablet, the page on a phone and a pinned photo all end in the same file. The store
changes it one step at a time (service/tests/test_settings.py counts with threads inside
one store). Here the whole way through the API is tried.
"""

from __future__ import annotations

import threading
from typing import Any

from service.tests.api_support import ApiCase
from tests.lib.client import Client

ROUNDS = 60
SETTINGS = "/api/v2/settings"


class ParallelWritersTest(ApiCase):
    """Six clients change different settings at once."""

    def writer(self, path: str, bodies: list[dict[str, Any]], failures: list[int]) -> None:
        client = Client(self.client.port, self.client.token_file)
        for body in bodies:
            status, _ = client.post(path, body)
            if status != 200:
                failures.append(status)

    def work(self) -> dict[str, tuple[str, list[dict[str, Any]]]]:
        """Return path and bodies of each writer. The last body of each has to hold in the end."""
        ids = [photo["id"] for photo in self.get("/api/v2/photos")[1]["photos"]]
        pins = [{"pinned": ids[i % 3] if i % 2 == 0 else None} for i in range(ROUNDS + 1)]
        sides = [{"shuffle": i % 2 == 1, "bar_side": "left"} for i in range(ROUNDS + 1)]
        return {
            "interval": (SETTINGS, [{"interval_s": 10 + i} for i in range(ROUNDS)]),
            "brightness": (SETTINGS, [{"brightness": 40 + i % 50} for i in range(ROUNDS)]),
            "sides": (SETTINGS, sides),
            "pinned": ("/api/v2/slideshow", pins),
            "night": (SETTINGS, [{"night_from": f"22:{i:02d}"} for i in range(ROUNDS)]),
            "names": (SETTINGS, [{"place_names": i % 2 == 0} for i in range(ROUNDS)]),
        }

    def run_writers(self, work: dict[str, tuple[str, list[dict[str, Any]]]]) -> list[int]:
        failures: list[int] = []
        threads = [
            threading.Thread(target=self.writer, args=(*job, failures)) for job in work.values()
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return failures

    def test_last_value_of_every_writer_holds(self) -> None:
        work = self.work()
        self.assertEqual(self.run_writers(work), [])
        last = {name: bodies[-1] for name, (_, bodies) in work.items()}
        state = self.state()
        show, device = state["slideshow"], state["device"]
        self.assertEqual(show["interval_s"], last["interval"]["interval_s"])
        self.assertEqual(device["brightness"], last["brightness"]["brightness"])
        self.assertEqual((show["shuffle"], state["layout"]["bar_side"]), (False, "left"))
        self.assertEqual(show["pinned"], last["pinned"]["pinned"])
        self.assertEqual(device["night_rest"]["from"], last["night"]["night_from"])
        self.assertEqual(show["place_names"]["enabled"], last["names"]["place_names"])

    def test_files_agree_with_the_service_and_nothing_is_left_beside_them(self) -> None:
        self.assertEqual(self.run_writers(self.work()), [])
        state = self.state()
        folder = self.stack.data_dir / "data/configuration"
        core = self.stored_settings()["core"]
        self.assertEqual(core["interval_s"], state["slideshow"]["interval_s"])
        self.assertEqual(core["brightness"], state["device"]["brightness"])
        self.assertEqual(core["night_from"], state["device"]["night_rest"]["from"])
        self.assertEqual(core["place_names"], state["slideshow"]["place_names"]["enabled"])
        names = [path.name for path in folder.iterdir()]
        leftovers = [name for name in names if name.startswith(".") or name.endswith(".new")]
        self.assertEqual(leftovers, [], names)
