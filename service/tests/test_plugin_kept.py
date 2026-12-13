"""What plugins keep across restarts, the least gap between fetches, and what a search is told."""

from __future__ import annotations

import json
import signal
import threading
import unittest
from typing import Any
from unittest import mock

from service.frame_service import app, files, journal
from service.frame_service.paths import Paths
from service.frame_service.plugins.kept import LIMIT_BYTES, KeptStore
from service.frame_service.plugins.worker import IDLE_S
from service.frame_service.write_window import WriteWindow
from service.tests.plugin_support import (
    CONTROLLED,
    FAILING,
    GOOD,
    SETTINGS,
    JournalCase,
    ManagerRig,
    WorkerRig,
    inputs,
    parsed,
    set_answer,
    write_plugin,
)
from tests.lib.temp import temp_dir

# A data part whose search answers with what it was told.
TOLD = """
    def search(request):
        previous = request["previous"]
        told = [previous and previous["mark"], request["kept"]]
        return {"results": [{"value": "x", "label": __import__("json").dumps(told)}]}
"""


class CountingWindow(WriteWindow):
    """A write window that counts how often the system was opened."""

    def __init__(self) -> None:
        """Create a window that never mounts anything."""
        super().__init__(False)
        self.openings = 0

    def __enter__(self) -> CountingWindow:
        """Count the opening."""
        self.openings += 1
        super().__enter__()
        return self


class Store(JournalCase):
    """The store writes seldom, together, completely, and forgets what is no longer wanted."""

    def setUp(self) -> None:
        super().setUp()
        self.folder = temp_dir(self) / "kept"
        self.window = CountingWindow()
        self.store = KeptStore(self.folder, self.window)

    def stored(self, identifier: str) -> Any:
        return json.loads((self.folder / f"{identifier}.json").read_text(encoding="utf-8"))

    def test_value_reaches_the_disk_with_the_flush_and_comes_back_after_a_restart(self) -> None:
        self.assertIsNone(self.store.get("alpha"))
        self.store.put("alpha", {"course": [1, 2], "name": "Höhe"})
        self.assertEqual(self.store.get("alpha"), {"course": [1, 2], "name": "Höhe"})
        self.assertFalse(self.folder.exists(), "nothing is written before the flush")
        self.store.flush()
        self.assertEqual(self.stored("alpha"), {"course": [1, 2], "name": "Höhe"})
        self.assertEqual((self.folder / "alpha.json").stat().st_mode & 0o777, 0o600)
        again = KeptStore(self.folder, self.window)
        self.assertEqual(again.get("alpha"), {"course": [1, 2], "name": "Höhe"})

    def test_all_changes_are_written_in_one_opening_and_nothing_without_a_change(self) -> None:
        self.store.put("alpha", {"a": 1})
        self.store.put("beta", {"b": 2})
        self.store.flush()
        self.assertEqual((self.window.openings, self.stored("beta")), (1, {"b": 2}))
        self.store.put("alpha", {"a": 1})
        self.store.flush()
        self.store.flush()
        self.assertEqual(self.window.openings, 1)
        self.store.put("alpha", {"a": 2})
        self.store.flush()
        self.assertEqual((self.window.openings, self.stored("alpha")), (2, {"a": 2}))

    def test_forgetting_removes_value_and_file_at_once(self) -> None:
        self.store.put("alpha", {"a": 1})
        self.store.flush()
        with mock.patch.object(files, "sync_directory") as flushed:
            self.store.forget("alpha")
        flushed.assert_called_once_with(self.folder)  # the removal survives a power cut
        self.assertIsNone(self.store.get("alpha"))
        self.assertEqual(list(self.folder.iterdir()), [])
        openings = self.window.openings
        self.store.forget("alpha")
        self.store.forget("never")
        self.assertEqual(self.window.openings, openings, "nothing to forget opens nothing")

    def test_forgetting_one_plugin_does_not_write_the_others(self) -> None:
        self.store.put("news", {"n": 1})
        for _ in range(3):
            self.store.forget("weather")  # switched off: looked at again and again
        self.assertEqual(self.window.openings, 0)
        self.assertFalse((self.folder / "news.json").exists(), "not written before its time")
        self.store.put("weather", {"w": 1})
        self.store.flush()
        self.store.put("news", {"n": 2})
        self.store.forget("weather")
        self.assertEqual((self.window.openings, self.stored("news")), (2, {"n": 1}))
        self.assertFalse((self.folder / "weather.json").exists())
        self.store.flush()
        self.assertEqual(self.stored("news"), {"n": 2})

    def test_values_are_at_hand_while_the_system_is_being_opened(self) -> None:
        opening, release = threading.Event(), threading.Event()

        class SlowWindow(WriteWindow):
            """A window whose opening takes until the test lets it go on."""

            def __enter__(self) -> WriteWindow:
                opening.set()
                release.wait(10)
                return super().__enter__()

        store = KeptStore(self.folder, SlowWindow(False))
        store.put("news", {"n": 1})
        writer = threading.Thread(target=store.flush)
        writer.start()
        self.addCleanup(writer.join)
        self.addCleanup(release.set)
        self.assertTrue(opening.wait(5))
        reader = threading.Thread(target=lambda: store.put("weather", store.get("news")))
        reader.start()
        reader.join(2)
        self.assertFalse(reader.is_alive(), "getting and putting do not wait for the disk")

    def test_unusable_or_oversized_file_counts_as_nothing_and_is_removed(self) -> None:
        self.folder.mkdir()
        (self.folder / "alpha.json").write_text("{broken", encoding="utf-8")
        (self.folder / "beta.json").write_text(json.dumps({"x": "y" * LIMIT_BYTES}))
        self.assertEqual((self.store.get("alpha"), self.store.get("beta")), (None, None))
        self.store.flush()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_tidy_removes_the_files_of_plugins_that_are_gone(self) -> None:
        for name in ("alpha", "gone"):
            self.store.put(name, {"a": 1})
        self.store.flush()
        with mock.patch.object(files, "sync_directory") as flushed:
            self.store.tidy({"alpha"})
        flushed.assert_called_once_with(self.folder)
        self.assertEqual([path.name for path in self.folder.iterdir()], ["alpha.json"])
        KeptStore(self.folder.parent / "missing", self.window).tidy(set())

    def test_failed_write_is_reported_and_tried_again(self) -> None:
        self.folder.parent.joinpath("kept").write_text("a file where the folder should be")
        self.store.put("alpha", {"a": 1})
        self.store.flush()
        self.assertIn("kept values of plugins: ", self.journal.getvalue())
        self.folder.unlink()
        self.store.flush()
        self.assertEqual(self.stored("alpha"), {"a": 1})


class Stopping(unittest.TestCase):
    """systemd stops the service with SIGTERM. What plugins keep is written before it ends."""

    def test_service_writes_the_kept_values_when_it_is_stopped(self) -> None:
        with (
            mock.patch.object(app, "App") as built,
            mock.patch.object(signal, "signal") as handle,
            mock.patch.object(Paths, "from_environment"),
        ):
            service = built.return_value
            service.serve.side_effect = lambda: handle.call_args[0][1](signal.SIGTERM, None)
            with self.assertRaises(SystemExit):
                app.main()
        self.assertEqual(handle.call_args[0][0], signal.SIGTERM)
        service.plugins.stop.assert_called_once_with()
        # Without it the system would stay writable: the timer that closes it dies with us.
        service.window.close_now.assert_called_once_with()

    def test_stop_of_the_manager_flushes(self) -> None:
        rig = ManagerRig(self)
        write_plugin(rig.plugins, "beta", CONTROLLED)
        manager = rig.build()
        manager.kept.put("beta", {"a": 1})
        manager.stop()
        stored = json.loads((rig.paths.plugin_kept / "beta.json").read_text(encoding="utf-8"))
        self.assertEqual(stored, {"a": 1})


class Keeping(JournalCase):
    """A data part hands over `keep` and gets it back as `kept`, also after a restart."""

    def kept_seen(self, rig: WorkerRig) -> Any:
        return (rig.worker.state.data or {})["seen"]["kept"]

    def test_keep_comes_back_as_kept_and_survives_a_restart_of_the_service(self) -> None:
        rig = WorkerRig(self)
        rig.step({**GOOD, "keep": {"course": [1]}})
        self.assertIsNone(self.kept_seen(rig))
        rig.step(GOOD, due=True)
        self.assertEqual(self.kept_seen(rig), {"course": [1]})
        rig.step(FAILING, due=True)
        rig.step({"setup": "Enter the key."}, due=True)
        self.assertEqual(rig.kept.get("probe"), {"course": [1]}, "untouched without `keep`")
        rig.kept.flush()
        restarted = WorkerRig(self)
        restarted.worker._kept = KeptStore(rig.kept._directory, rig.kept._window)
        restarted.step(GOOD)
        seen = (restarted.worker.state.data or {})["seen"]
        self.assertEqual((seen["previous"], seen["kept"]), (None, {"course": [1]}))

    def test_keep_null_keeps_nothing_and_a_wrong_keep_fails_the_fetch(self) -> None:
        rig = WorkerRig(self)
        rig.step({**GOOD, "keep": {"a": 1}})
        rig.step({**GOOD, "keep": None}, due=True)
        self.assertIsNone(rig.kept.get("probe"))
        rig.step({**GOOD, "keep": {"a": 2}}, due=True)
        for wrong, said in (([1], "keep must be an object"), ({"x": "y" * 64_000}, "64 kB")):
            journal._last_note.clear()
            rig.step({**GOOD, "keep": wrong}, due=True)
            self.assertEqual(rig.worker.state.status, "stale")
            self.assertIn(said, self.journal.getvalue())
        self.assertEqual(rig.kept.get("probe"), {"a": 2})

    def test_switched_off_plugin_keeps_nothing(self) -> None:
        rig = WorkerRig(self)
        rig.step({**GOOD, "keep": {"a": 1}})
        rig.kept.flush()
        rig.inputs = inputs("first", enabled=False)
        self.assertEqual(rig.step(), IDLE_S)
        self.assertIsNone(rig.kept.get("probe"))
        self.assertEqual(list(rig.kept._directory.iterdir()), [])


class Gap(JournalCase):
    """`min_gap_s`: the data part is never started sooner after its last start."""

    def test_description_takes_a_whole_number_up_to_a_day_and_needs_a_data_part(self) -> None:
        self.assertEqual(parsed(True, interval_s=600, min_gap_s=90).min_gap_s, 90)
        self.assertEqual(parsed(True, interval_s=600).min_gap_s, 0)
        for wrong in (0, -5, 1.5, "60", True, 86401):
            with self.assertRaisesRegex(ValueError, "min_gap_s must be a whole number"):
                parsed(True, interval_s=600, min_gap_s=wrong)
        with self.assertRaisesRegex(ValueError, "min_gap_s is given but there is no source.py"):
            parsed(min_gap_s=60)

    def test_changed_inputs_and_retries_wait_for_the_gap(self) -> None:
        rig = WorkerRig(self, retry_base_s=20, min_gap_s=90)
        rig.step(GOOD)
        rig.inputs = inputs("second")
        self.near(rig.step(), 90)
        self.assertEqual((rig.fetches, rig.worker.state.status), (1, "ok"))
        rig.worker.retry()
        self.near(rig.step(due=True), 90)
        self.assertEqual(rig.fetches, 1)
        rig.worker._started -= 90  # type: ignore[operator]  # as if the gap had passed
        self.near(rig.step(FAILING), 20)
        self.assertEqual(rig.fetches, 2)
        self.near(rig.step(due=True), 90)
        self.assertEqual(rig.fetches, 2, "the retry after 20 s waits for the gap as well")

    def test_without_a_gap_changed_inputs_fetch_at_once(self) -> None:
        rig = WorkerRig(self)
        rig.step(GOOD)
        rig.inputs = inputs("second")
        rig.step()
        self.assertEqual(rig.fetches, 2)


class Search(JournalCase):
    """A search is told the data and the kept value of its plugin."""

    def test_search_gets_previous_and_kept(self) -> None:
        rig = ManagerRig(self)
        directory = write_plugin(rig.plugins, "beta", CONTROLLED + TOLD, settings=SETTINGS)
        manager = rig.build()

        def told() -> Any:
            return json.loads(manager.search("beta", "pick", "ab")[0]["label"])

        self.assertEqual(told(), [None, None])
        manager.configure({"beta": {"enabled": True}})
        set_answer(directory, {"data": {"mark": 7}, "keep": {"since": 3}})
        rig.step("beta")
        self.assertEqual(told(), [7, {"since": 3}])
