"""Live mode: a plugin is fetched more often while its large view is open on the device.

The rules are in docs/plugins.md. The worker is told by a callable how long
live mode still lasts. Here that is the real `Presence` on the clock of the test.
"""

from __future__ import annotations

import os
from dataclasses import replace
from typing import Any
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.presence import LIVE_MAX_S, REPORT_VALID_S, Presence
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
from tests.lib.temp import temp_dir

REGULAR_S, LIVE_S = 600, 30
INCOMPLETE = {**GOOD, "incomplete": True}


class LiveCase(JournalCase):
    """Base: the plugin `probe` with a live interval, and a display that reports to a presence."""

    def rig(self, **changes: Any) -> WorkerRig:
        described = {"interval_s": REGULAR_S, "live_interval_s": LIVE_S, "detail": True}
        rig = WorkerRig(self, **{**described, **changes})
        self.dark = False
        self.presence = Presence(lambda: self.dark, rig.clock)
        self.presence.changed = rig.worker.wake
        rig.worker._live_left = lambda: self.presence.live_seconds_left("probe")
        return rig

    def seen(self, rig: WorkerRig) -> dict[str, Any]:
        seen: dict[str, Any] = (rig.worker.state.data or {})["seen"]
        return seen

    def opened(self, **changes: Any) -> WorkerRig:
        """Return a rig that fetched once, long ago, and whose large view has just been opened."""
        rig = self.rig(**changes)
        rig.step(GOOD)
        rig.ahead += 100
        self.presence.note_detail("probe")
        return rig


class Beginning(LiveCase):
    """Opening the large view starts live mode."""

    def test_an_old_state_is_fetched_anew_at_once_and_the_data_part_is_told(self) -> None:
        rig = self.rig()
        self.near(rig.step(GOOD), REGULAR_S)
        self.assertIs(self.seen(rig)["live"], False)
        rig.ahead += 100
        self.presence.note_detail("probe")
        self.near(rig.step(), LIVE_S)
        self.assertEqual((rig.fetches, self.seen(rig)["live"]), (2, True))

    def test_a_fresh_state_is_fetched_when_the_live_interval_is_over(self) -> None:
        rig = self.rig()
        rig.step(GOOD)
        rig.ahead += 10
        self.presence.note_detail("probe")
        self.near(rig.step(), LIVE_S - 10)
        self.assertEqual(rig.fetches, 1)
        rig.ahead += LIVE_S - 10
        rig.step()
        self.assertEqual(rig.fetches, 2)

    def test_the_view_of_another_plugin_changes_nothing(self) -> None:
        rig = self.rig()
        rig.step(GOOD)
        rig.ahead += 100
        self.presence.note_detail("other")
        self.near(rig.step(), REGULAR_S - 100)
        self.assertEqual(rig.fetches, 1)

    def test_a_plugin_without_live_interval_is_never_fetched_faster(self) -> None:
        rig = WorkerRig(self, interval_s=REGULAR_S)
        rig.live_left = 500.0
        rig.step(GOOD)
        rig.ahead += 100
        self.near(rig.step(), REGULAR_S - 100)
        self.assertEqual((rig.fetches, (rig.worker.state.data or {})["seen"]["live"]), (1, False))


class Running(LiveCase):
    """While the view is open the live interval replaces the regular pause."""

    def test_it_repeats_at_the_live_interval_whatever_the_data_part_asks_for(self) -> None:
        rig = self.opened()
        self.near(rig.step({**GOOD, "next_s": 1800}), LIVE_S)
        for fetches in (3, 4, 5):
            rig.ahead += LIVE_S - 12  # the rest is room for the time the fetches really take
            rig.step()
            self.assertEqual(rig.fetches, fetches - 1, "not before the interval is over")
            rig.ahead += 12
            self.presence.note_detail("probe")  # the display repeats its report
            self.near(rig.step(), LIVE_S)
            self.assertEqual(rig.fetches, fetches)

    def test_min_gap_still_holds(self) -> None:
        rig = self.opened(min_gap_s=20)
        rig.step()
        rig.ahead += 5
        rig.inputs = inputs("second")
        self.near(rig.step(), 15)
        self.assertEqual(rig.fetches, 2, "a changed setting waits for the gap in live mode too")
        rig.ahead += 15
        rig.step()
        self.assertEqual(rig.fetches, 3)

    def test_never_faster_than_the_hard_lower_bound_whatever_a_description_says(self) -> None:
        rig = self.opened()
        entry = rig.worker._entry
        assert entry.manifest is not None  # noqa: S101 - the rig wrote a valid description
        rig.worker._entry = replace(entry, manifest=replace(entry.manifest, live_interval_s=2))
        self.near(rig.step(), 10)
        rig.ahead += 3
        rig.step()
        self.assertEqual(rig.fetches, 2)

    def test_after_a_failure_the_growing_pauses_hold(self) -> None:
        rig = self.opened(retry_base_s=40)
        for pause in (40, 80):
            self.near(rig.step(FAILING, due=True), pause)
        rig.ahead += LIVE_S + 1
        rig.step()
        self.assertEqual(rig.fetches, 3, "the live interval does not hurry a source that is down")
        self.near(rig.step(GOOD, due=True), LIVE_S)
        self.assertIs(self.seen(rig)["live"], True)

    def test_incomplete_data_are_completed_no_later_than_the_next_live_fetch(self) -> None:
        rig = self.opened(retry_base_s=40)
        self.near(rig.step(INCOMPLETE), LIVE_S)
        rig.ahead += LIVE_S
        self.near(rig.step(GOOD), LIVE_S)
        self.assertEqual(rig.fetches, 3)

    def test_without_network_it_waits_as_always(self) -> None:
        rig = self.opened(network=["example.org"])
        rig.online = False
        self.near(rig.step(), 20)
        self.assertEqual((rig.fetches, rig.worker.state.status), (1, "stale"))


class Ending(LiveCase):
    """Live mode ends by itself. Afterwards the regular rhythm holds again."""

    def live(self) -> WorkerRig:
        rig = self.opened()
        rig.step()
        self.assertEqual(rig.fetches, 2)
        return rig

    def is_over(self, rig: WorkerRig, since_fetch: float) -> None:
        """Check that the worker goes back to the regular pause without one more fetch."""
        self.near(rig.step(), REGULAR_S - since_fetch)
        self.assertEqual(rig.fetches, 2)
        rig.ahead += REGULAR_S - since_fetch
        rig.step()
        self.assertEqual((rig.fetches, self.seen(rig)["live"]), (3, False))

    def test_closing_the_view(self) -> None:
        rig = self.live()
        rig.ahead += LIVE_S
        self.presence.note_detail(None)
        self.is_over(rig, LIVE_S)

    def test_opening_another_view(self) -> None:
        rig = self.live()
        rig.ahead += LIVE_S
        self.presence.note_detail("other")
        self.is_over(rig, LIVE_S)

    def test_a_report_that_is_not_repeated_runs_out(self) -> None:
        rig = self.rig(live_interval_s=200)
        rig.step(GOOD)
        self.presence.note_detail("probe")
        self.near(rig.step(), 200)  # the worker wakes for the next live fetch ...
        rig.ahead += 200
        self.assertGreater(200, REPORT_VALID_S)
        self.near(rig.step(), REGULAR_S - 200)  # ... and finds live mode over
        self.assertEqual(rig.fetches, 1)

    def test_ten_minutes_after_opening_however_often_the_report_is_repeated(self) -> None:
        rig = self.rig(interval_s=3600)
        rig.step(GOOD)
        self.presence.note_detail("probe")
        for _ in range(int(LIVE_MAX_S / LIVE_S) - 1):
            rig.ahead += LIVE_S
            self.presence.note_detail("probe")
            rig.step()
        self.assertEqual((rig.fetches, self.seen(rig)["live"]), (int(LIVE_MAX_S / LIVE_S), True))
        rig.ahead += LIVE_S
        self.presence.note_detail("probe")
        self.near(rig.step(), 3600 - LIVE_S)
        self.assertEqual(rig.fetches, int(LIVE_MAX_S / LIVE_S))

    def test_the_night_rest(self) -> None:
        rig = self.live()
        rig.ahead += LIVE_S
        self.dark = True
        self.is_over(rig, LIVE_S)

    def test_switching_the_plugin_off(self) -> None:
        rig = self.live()
        rig.inputs = inputs("first", enabled=False)
        rig.ahead += LIVE_S
        rig.step()
        self.assertEqual((rig.fetches, rig.worker.state.status), (2, "empty"))


class Wiring(JournalCase):
    """The manager hands every worker the question, and the app answers it from the display."""

    def test_the_manager_asks_for_the_plugin_of_the_worker(self) -> None:
        rig = ManagerRig(self)
        described: dict[str, Any] = {"live_interval_s": LIVE_S, "detail": True, "interval_s": 600}
        set_answer(write_plugin(rig.plugins, "planes", CONTROLLED, **described), GOOD)
        set_answer(write_plugin(rig.plugins, "trains", CONTROLLED, **described), GOOD)
        manager = rig.build()
        manager.configure({"planes": {"enabled": True}, "trains": {"enabled": True}})
        manager.live_left = lambda identifier: 100.0 if identifier == "planes" else 0.0
        rig.step("planes")
        rig.step("trains")
        self.assertEqual((rig.seen("planes")["live"], rig.seen("trains")["live"]), (True, False))

    def test_the_app_answers_from_the_report_of_the_display_and_wakes_the_workers(self) -> None:
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(temp_dir(self))}):
            app = App(Paths.from_environment())
        self.assertEqual(app.plugins.live_left, app.presence.live_seconds_left)
        with mock.patch.object(app.plugins, "reconsider") as reconsider:
            app.presence.changed = app.plugins.reconsider
            app.presence.note_detail(None)
            app.presence.note_detail("clock")
        reconsider.assert_called_once_with()
