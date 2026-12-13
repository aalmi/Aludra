"""Tests of the plugin workers and the plugin manager, with real processes and tiny plugins."""

from __future__ import annotations

import json
import time
from typing import Any

from service.frame_service.plugins import values
from service.frame_service.plugins.errors import SearchError, UnknownPluginError
from service.frame_service.plugins.worker import IDLE_S, PluginState
from service.frame_service.supervisor import Supervisor
from service.tests.plugin_support import (
    BERLIN,
    BROKEN,
    BROKEN_SAID,
    CONTROLLED,
    FAILING,
    GOOD,
    HEALTHY,
    SEARCHING,
    SETTINGS,
    WRITING,
    JournalCase,
    ManagerRig,
    WorkerRig,
    inputs,
    set_answer,
    write_plugin,
)
from tests.lib.waiting import wait_until


class States(JournalCase):
    """What a plugin shows after its fetches went well or wrong."""

    def test_empty_before_the_first_fetch_then_ok_with_data_and_time(self) -> None:
        rig = WorkerRig(self)
        self.assertEqual(rig.worker.state, PluginState("empty"))
        before = int(time.time())
        rig.step(GOOD)
        state = rig.worker.state
        self.assertEqual((state.status, state.message, rig.news), ("ok", None, 1))
        self.assertEqual((state.data or {})["mark"], 1)
        self.assertTrue(before <= (state.updated or 0) <= time.time())
        rig.step()
        self.assertEqual(rig.fetches, 1)

    def test_failed_fetch_keeps_the_data_as_stale_while_the_inputs_are_the_same(self) -> None:
        rig = WorkerRig(self)
        rig.step(GOOD)
        good = rig.worker.state
        rig.step(FAILING, due=True)
        self.assertEqual(rig.worker.state, PluginState("stale", good.data, good.updated))
        self.assertIn(
            "plugin probe: RuntimeError: RuntimeError: source down", self.journal.getvalue()
        )
        rig.step({"data": {"mark": 2}}, due=True)
        seen = (rig.worker.state.data or {})["seen"]
        self.assertEqual(
            (rig.worker.state.status, seen["previous"], seen["changed"]), ("ok", 1, False)
        )

    def test_failed_fetch_after_changed_inputs_empties_the_plugin(self) -> None:
        rig = WorkerRig(self)
        rig.step(GOOD)
        rig.inputs = inputs("second")
        rig.step(FAILING)
        self.assertEqual((rig.worker.state, rig.fetches), (PluginState("empty"), 2))
        rig.step(GOOD, due=True)
        seen = (rig.worker.state.data or {})["seen"]
        self.assertEqual((seen["previous"], seen["changed"]), (None, False))

    def test_setup_shows_the_sentence_and_no_data(self) -> None:
        rig = WorkerRig(self)
        rig.step(GOOD)
        self.near(rig.step({"setup": "Enter  the key."}, due=True), 60)
        self.assertEqual(rig.worker.state, PluginState("setup", message="Enter the key."))
        rig.step(GOOD, due=True)
        self.assertIsNone((rig.worker.state.data or {})["seen"]["previous"])

    def test_plugin_that_cannot_be_loaded_is_an_error_and_not_run_again(self) -> None:
        rig = WorkerRig(self, "def fetch(request:\n")
        rig.step()
        state = rig.worker.state
        self.assertEqual((state.status, state.data), ("error", None))
        self.assertIn("SyntaxError", state.message or "")
        rig.inputs = inputs("second")
        rig.worker.retry()
        self.assertEqual((rig.step(due=True), rig.fetches), (IDLE_S, 1))
        self.assertEqual(rig.worker.state, state)

    def test_switched_off_plugin_has_no_data_and_no_files(self) -> None:
        rig = WorkerRig(self)
        rig.step(GOOD)
        (rig.files_dir / "picture.jpg").write_bytes(b"jpeg")
        rig.inputs = inputs("first", enabled=False)
        self.assertEqual(rig.step(due=True), IDLE_S)
        self.assertEqual((rig.worker.state, rig.fetches, rig.news), (PluginState("empty"), 1, 2))
        self.assertFalse(rig.files_dir.exists())
        rig.step()
        self.assertEqual(rig.news, 2)
        rig.inputs = inputs("first")
        rig.step()
        self.assertEqual(
            (rig.fetches, (rig.worker.state.data or {})["seen"]["previous"]), (2, None)
        )

    def test_files_over_the_limit_fail_the_fetch_and_are_removed(self) -> None:
        rig = WorkerRig(self, WRITING)
        rig.inputs = inputs("first", files=2)
        rig.step()
        self.assertEqual(rig.worker.state.status, "ok")
        self.assertEqual(len(list(rig.files_dir.iterdir())), 2)
        rig.inputs = inputs("first", files=3)
        rig.step(due=True)
        self.assertEqual(rig.worker.state.status, "stale")
        self.assertFalse(rig.files_dir.exists())
        self.assertIn("its files exceed the limit and were removed", self.journal.getvalue())


class Rhythm(JournalCase):
    """When the next fetch is due after success, failure and incomplete data."""

    def test_after_success_the_interval_or_what_the_plugin_asked_for(self) -> None:
        rig = WorkerRig(self, interval_s=600)
        self.near(rig.step(GOOD), 600)
        self.near(rig.step({**GOOD, "next_s": 1800}, due=True), 1800)
        self.near(rig.step({**GOOD, "next_s": 5}, due=True), 60)

    def test_failures_are_retried_with_growing_pauses(self) -> None:
        rig = WorkerRig(self, retry_base_s=20)
        for pause in (20, 40, 80, 160):
            self.near(rig.step(FAILING, due=True), pause)
        self.near(rig.step(GOOD, due=True), 60)
        self.near(rig.step(FAILING, due=True), 20)

    def test_incomplete_data_is_shown_and_completed_with_growing_pauses(self) -> None:
        rig = WorkerRig(self, retry_base_s=20, interval_s=70)
        for pause in (20, 40, 70, 70):
            self.near(rig.step({**GOOD, "incomplete": True}, due=True), pause)
            self.assertEqual(rig.worker.state.status, "ok")
        self.near(rig.step({"data": {}, "incomplete": True, "next_s": 60}, due=True), 60)
        self.near(rig.step(GOOD, due=True), 70)
        self.near(rig.step({**GOOD, "incomplete": True}, due=True), 20)

    def test_retry_repeats_a_failed_or_incomplete_fetch_at_once_and_wake_does_not(self) -> None:
        rig = WorkerRig(self)
        rig.step(FAILING)
        rig.worker.wake()
        rig.step()
        self.assertEqual(rig.fetches, 1)
        rig.worker.retry()
        self.near(rig.step({**GOOD, "incomplete": True}), 20)
        self.assertEqual(rig.fetches, 2)
        rig.worker.retry()
        rig.step(GOOD)
        self.assertEqual(rig.fetches, 3)
        rig.worker.retry()
        rig.step()
        self.assertEqual(rig.fetches, 3)


class ManagerCase(JournalCase):
    """Base: a manager over the plugins alpha (display only), beta, gamma and a faulty one."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = ManagerRig(self)
        write_plugin(self.rig.plugins, "alpha", settings=SETTINGS)
        described: dict[str, Any] = {"uses": ["place", "language"], "settings": SETTINGS}
        self.beta = write_plugin(self.rig.plugins, "beta", CONTROLLED + SEARCHING, **described)
        write_plugin(self.rig.plugins, "gamma", HEALTHY, settings=SETTINGS)
        write_plugin(self.rig.plugins, "faulty", api=99)
        set_answer(self.beta, GOOD)
        self.manager = self.rig.build()

    def configure(self, identifier: str = "beta", **change: Any) -> None:
        self.manager.configure({identifier: change})


class Requests(ManagerCase):
    """The request a data part gets, and which changes make the worker fetch."""

    def test_request_holds_settings_wanted_context_previous_and_files_dir(self) -> None:
        self.configure(enabled=True, settings={"token": "s3cret"})
        self.rig.step("beta")
        seen = self.rig.seen("beta")
        chosen = {"city": "Berlin", "unit": "c", "token": "s3cret", "pick": []}
        self.assertEqual(seen["settings"], chosen)
        self.assertEqual(seen["context"], {"place": BERLIN, "language": "de"})
        self.assertEqual((seen["previous"], seen["changed"]), (None, False))
        self.assertEqual(seen["files_dir"], str(self.rig.paths.plugin_files / "beta"))
        self.assertEqual((seen["kept"], seen["allowed"], seen["online"]), (None, [], True))
        names = ["allowed", "changed", "context", "current_photo", "files_dir", "kept", "live"]
        names += ["online", "photos", "plugin_dir", "previous", "settings"]
        self.assertEqual(sorted(seen), names)
        self.assertIs(seen["live"], False)
        self.assertEqual(self.rig.executor.jobs[0].files_dir, self.rig.paths.plugin_files / "beta")

    def test_changed_is_true_exactly_when_settings_or_context_differ(self) -> None:
        self.configure(enabled=True)
        self.rig.step("beta")
        self.configure(settings={"city": "Musterstadt"})
        self.rig.step("beta")
        seen = self.rig.seen("beta")
        self.assertEqual(
            (seen["changed"], seen["previous"], len(self.rig.executor.jobs)), (True, 1, 2)
        )
        self.assertEqual(seen["settings"]["city"], "Musterstadt")
        self.rig.context["language"] = "en"
        self.manager.reconsider()
        self.rig.step("beta")
        seen = self.rig.seen("beta")
        self.assertEqual((seen["changed"], seen["context"]["language"]), (True, "en"))
        self.manager._workers["beta"]._pace._next = 0.0
        self.rig.step("beta")
        self.assertEqual(
            (self.rig.seen("beta")["changed"], len(self.rig.executor.jobs)), (False, 4)
        )

    def test_only_what_the_data_part_works_from_makes_it_fetch(self) -> None:
        self.configure(enabled=True)
        self.rig.step("beta")
        self.configure(settings={"unit": "f"})
        self.rig.context["country"] = "AT"
        self.manager.reconsider()
        self.rig.step("beta")
        self.assertEqual(len(self.rig.executor.jobs), 1)
        self.assertEqual(self.manager.view("beta").settings["unit"], "f")
        self.configure(settings={"pick": [{"value": "ACME", "label": "Acme"}]})
        self.rig.step("beta")
        self.assertEqual(len(self.rig.executor.jobs), 2)
        set_answer(self.beta, FAILING)
        self.manager._workers["beta"]._pace._next = 0.0
        self.rig.step("beta")
        self.assertEqual(self.manager.view("beta").state.status, "stale")
        self.manager.network_restored()
        self.rig.step("beta")
        self.assertEqual(len(self.rig.executor.jobs), 4)


class Isolation(JournalCase):
    """A broken plugin harms only itself."""

    slowest_view = 0.0

    def statuses(self, rig: ManagerRig) -> dict[str, str]:
        started = time.monotonic()
        views = rig.manager.views()
        self.slowest_view = max(self.slowest_view, time.monotonic() - started)
        return {view.entry.id: view.state.status for view in views}

    def test_hanging_crashing_and_lying_plugins_leave_the_others_alone(self) -> None:
        rig = ManagerRig(self)
        for name, source in {**BROKEN, "good_a": HEALTHY, "good_b": HEALTHY}.items():
            write_plugin(rig.plugins, name, source)
        manager = rig.build()
        manager._executor.time_limit_s = 2.5
        manager.configure({name: {"enabled": True} for name in manager.catalog})
        self.addCleanup(manager.configure, {name: {"enabled": False} for name in manager.catalog})
        supervisor = Supervisor(restart_pause_s=0.1)
        manager.start(supervisor)
        healthy = {"good_a": "ok", "good_b": "ok"}
        reached = wait_until(lambda: {**self.statuses(rig), **healthy} == self.statuses(rig))
        hanging_tried = manager._workers["hang"]._tried_fingerprint
        workers = manager._workers.values()
        tried = wait_until(
            lambda: self.statuses(rig) and all(w._tried_fingerprint for w in workers)
        )
        said = self.journal.getvalue()
        self.assertTrue(reached, self.statuses(rig))
        self.assertIsNone(hanging_tried, "the healthy plugins waited for the hanging one")
        self.assertTrue(tried, said)
        broken = {"hang": "empty", "crash": "empty", "nonsense": "empty", "toomuch": "empty"}
        self.assertEqual(self.statuses(rig), {**broken, "syntax": "error", **healthy})
        self.assertEqual(manager.view("good_a").state.data, {"value": 1})
        self.assertIn("SyntaxError", manager.view("syntax").state.message or "")
        for line in BROKEN_SAID:
            self.assertIn(line, said)
        self.assertNotIn("Traceback", said)
        self.assertNotIn("is restarted", said)
        self.assertEqual([thread.is_alive() for thread in supervisor.threads], [True] * 8)
        self.assertLess(self.slowest_view, 1.0)


class ManagerDoor(ManagerCase):
    """Order, choices, searches, files and views as the API layers get them."""

    def test_order_follows_the_user_and_unplaced_plugins_follow_by_name(self) -> None:
        self.assertEqual(self.manager.order(), ["alpha", "beta", "faulty", "gamma"])
        self.rig.store.change(lambda document: document.update(order=["gamma", "ghost", "alpha"]))
        self.assertEqual(self.manager.order(), ["gamma", "alpha", "beta", "faulty"])
        self.assertEqual([view.entry.id for view in self.manager.views()], self.manager.order())

    def test_configure_places_a_plugin_at_a_position(self) -> None:
        self.configure("gamma", position=0)
        self.assertEqual(self.manager.order(), ["gamma", "alpha", "beta", "faulty"])
        self.configure("gamma", position=99)
        self.assertEqual(self.manager.order(), ["alpha", "beta", "faulty", "gamma"])
        self.configure("beta", position=-3)
        self.assertEqual(self.manager.order(), ["beta", "alpha", "faulty", "gamma"])
        self.manager.configure({"gamma": {"position": 0}, "alpha": {"position": 0}})
        self.assertEqual(self.manager.order(), ["alpha", "gamma", "beta", "faulty"])
        self.assertEqual(self.rig.news, 4)

    def test_unknown_plugin_and_invalid_values_store_nothing(self) -> None:
        good = {"enabled": True, "settings": {"city": "Musterstadt"}}
        for name in ("ghost", "faulty", "../beta"):
            with self.assertRaises(UnknownPluginError, msg=name):
                self.manager.configure({"alpha": good, name: {"enabled": True}})
        bad: dict[str, dict[str, Any]] = {
            "enabled": {"enabled": "yes"},
            "settings": {"settings": {"nope": 1}},
            "city": {"settings": {"city": "x" * 201}},
            "token": {"settings": {"token": 5}},
            "position": {"position": "first"},
        }
        for key, change in bad.items():
            with self.assertRaises(values.InvalidValueError, msg=key) as caught:
                self.manager.configure({"alpha": good, "beta": change})
            self.assertEqual(caught.exception.key, key)
        self.assertEqual(self.rig.store.get()["plugins"], {})
        stored = [self.rig.paths.settings_file.exists(), self.rig.paths.secrets_file.exists()]
        self.assertEqual((stored, self.rig.news), ([False, False], 0))
        self.configure(settings={"token": "s3cret"})
        self.configure(settings={"city": "Musterstadt"}, enabled=True)
        expected = {"enabled": True, "settings": {"city": "Musterstadt"}}
        self.assertEqual(self.rig.store.get()["plugins"]["beta"], expected)
        self.assertEqual(self.rig.secrets.of_plugin("beta"), {"token": "s3cret"})

    def test_search_asks_the_data_part(self) -> None:
        self.configure(settings={"city": "Musterstadt"})
        hits = self.manager.search("beta", "pick", "acme" * 30)
        self.assertEqual(hits, [{"value": "A" * 80, "label": "pick Musterstadt de"}])
        with self.assertRaises(SearchError) as caught:
            self.manager.search("beta", "pick", "setup")
        self.assertEqual((str(caught.exception), caught.exception.setup), ("Enter the key.",) * 2)
        for query in ("odd", "raise"):
            with self.assertRaises(SearchError) as caught:
                self.manager.search("beta", "pick", query)
            self.assertIsNone(caught.exception.setup)
        with self.assertRaisesRegex(SearchError, "no function search"):
            self.manager.search("gamma", "pick", "acme")
        for name, key in (
            ("beta", "city"),
            ("beta", "nope"),
            ("alpha", "pick"),
            ("faulty", "pick"),
        ):
            with self.assertRaises(UnknownPluginError, msg=name + key):
                self.manager.search(name, key, "acme")

    def test_file_gives_only_plain_files_of_the_plugin(self) -> None:
        files = self.rig.paths.plugin_files / "beta"
        (files / "folder").mkdir(parents=True)
        for name in ("photo.jpg", ".hidden", "folder/inner.jpg"):
            (files / name).write_bytes(b"jpeg")
        outside = self.rig.root / "secret.txt"
        outside.write_text("s3cret", encoding="utf-8")
        (files / "link.jpg").symlink_to(outside)
        (files / "same.jpg").symlink_to(files / "photo.jpg")
        self.assertEqual(self.manager.file("beta", "photo.jpg"), files / "photo.jpg")
        names = ["../beta/photo.jpg", str(files / "photo.jpg"), ".hidden", "link.jpg", "same.jpg"]
        names += [
            "folder",
            "folder/inner.jpg",
            "missing.jpg",
            "",
            ".",
            "..",
            "x" * 101,
            "pho to.jpg",
        ]
        for name in names:
            self.assertIsNone(self.manager.file("beta", name), name)
        for plugin in ("alpha", "ghost", "faulty", "../beta", "."):
            self.assertIsNone(self.manager.file(plugin, "photo.jpg"), plugin)

    def test_views_show_faults_states_and_keep_secrets_out_of_the_public_values(self) -> None:
        faulty = self.manager.view("faulty")
        state = PluginState("error", message="plugin interface 99 is not supported")
        self.assertEqual((faulty.enabled, faulty.settings, faulty.state), (False, {}, state))
        with self.assertRaises(UnknownPluginError):
            self.manager.view("ghost")
        self.assertEqual(self.manager.view("alpha").state, PluginState("empty"))
        self.manager.configure({name: {"enabled": True} for name in ("alpha", "beta")})
        self.configure(settings={"token": "s3cret"})
        self.assertEqual(self.manager.view("alpha").state, PluginState("ok"))
        self.assertEqual(self.manager.view("beta").state, PluginState("empty"))
        self.rig.step("beta")
        self.configure(enabled=False)
        self.assertEqual(self.manager.view("beta").state, PluginState("empty"))
        shown = []
        for view in self.manager.views():
            manifest = view.entry.manifest
            shown.append(values.public(manifest, view.settings) if manifest else {})
        self.assertEqual(self.manager.view("beta").settings["token"], "s3cret")
        self.assertEqual([public.get("token") for public in shown], [False, True, None, False])
        self.assertNotIn("s3cret", json.dumps(shown))
