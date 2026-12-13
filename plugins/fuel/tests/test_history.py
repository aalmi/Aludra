"""The course of the prices: it grows with changes, is cut, and comes back through `previous`."""

from __future__ import annotations

import json
from typing import Any

from plugins.fuel import history
from plugins.fuel.tests import support
from plugins.fuel.tests.support import entry, station_id

HOUR_S = 3600
FIRST, SECOND, THIRD = station_id(1), station_id(2), station_id(3)


class HistoryTest(support.FuelCase):
    """What `fetch` notes from run to run. Every run is a process of its own."""

    def run_with(
        self, previous: Any, seconds: int, *stations: dict[str, Any], **settings: Any
    ) -> Any:
        """Let time pass and fetch these stations. `previous` passes through JSON like in use."""
        self.net.answer = support.listing(list(stations))
        handed_back = None if previous is None else self.later(previous, seconds)
        return self.fetch(handed_back, **settings)["data"]

    def test_first_fetch_notes_the_cheapest_open_stations_of_every_fuel(self) -> None:
        data = self.fetch()["data"]
        self.assertEqual(list(data["history"]), [SECOND, station_id(6), FIRST])
        self.assertEqual(data["history"][SECOND], [[self.now, 1.719, 1.659, 1.569]])

    def test_favourite_is_followed_even_when_dear_or_closed(self) -> None:
        favourite = {"value": station_id(4), "label": "Freie Tankstelle Lindenhof"}
        data = self.fetch(favourite=favourite)["data"]
        self.assertEqual(next(iter(data["history"])), station_id(4))
        self.assertEqual(data["history"][station_id(4)], [[self.now, 1.699, None, 1.549]])
        gone = self.fetch(favourite={"value": station_id(99), "label": "x"})["data"]
        self.assertNotIn(station_id(99), gone["history"])

    def test_a_point_is_added_only_when_a_price_changed(self) -> None:
        start = self.now
        data = self.run_with(None, 0, entry(1))
        data = self.run_with(data, 600, entry(1))
        self.assertEqual(data["history"][FIRST], [[start, 1.759, 1.699, 1.599]])
        data = self.run_with(data, 600, entry(1, e10=1.709))
        data = self.run_with(data, 600, entry(1, e10=1.709, diesel=None))
        expected = [
            [start, 1.759, 1.699, 1.599],
            [start + 1200, 1.759, 1.709, 1.599],
            [start + 1800, 1.759, 1.709, None],
        ]
        self.assertEqual(data["history"][FIRST], expected)

    def test_points_older_than_two_days_go_except_the_one_that_still_held(self) -> None:
        start = self.now
        data = self.run_with(None, 0, entry(1, e5=1.709))
        data = self.run_with(data, HOUR_S, entry(1, e5=1.719))
        data = self.run_with(data, HOUR_S, entry(1, e5=1.729))
        data = self.run_with(data, 47 * HOUR_S + 1, entry(1, e5=1.739))
        times = [point[0] for point in data["history"][FIRST]]
        gap = start + 2 * HOUR_S + 1  # nothing was seen for 47 hours
        self.assertEqual(times, [start + HOUR_S, start + 2 * HOUR_S, gap, self.now])
        data = self.run_with(data, 60 * HOUR_S, entry(1, e5=1.739))
        before = self.now - 60 * HOUR_S
        expected = [
            [before, 1.739, 1.699, 1.599],
            [before + 1, *history.GAP],
            [self.now, 1.739, 1.699, 1.599],
        ]
        self.assertEqual(data["history"][FIRST], expected)

    def test_never_more_than_96_points_a_station(self) -> None:
        data: Any = None
        for step in range(120):
            data = self.run_with(data, 600, entry(1, e5=round(1.5 + step / 1000, 3)))
        points = data["history"][FIRST]
        self.assertEqual(len(points), 96)
        self.assertEqual(points[-1], [self.now, 1.619, 1.699, 1.599])
        self.assertEqual(points[0][1], 1.524)

    def test_followed_stations_stay_followed_while_there_is_room(self) -> None:
        cheap = [entry(number, e5=1.5, e10=1.5, diesel=1.5) for number in (1, 2, 3)]
        dear = [entry(number) for number in range(4, 20)]
        data = self.run_with(None, 0, *cheap, *dear)
        self.assertEqual(list(data["history"]), [FIRST, SECOND, THIRD])
        risen = [entry(number, e5=1.9, e10=1.9, diesel=1.9) for number in (1, 2, 3)]
        data = self.run_with(data, 600, *risen, *dear)
        followed = list(data["history"])
        self.assertEqual(followed[:3], [station_id(4), station_id(5), station_id(6)])
        self.assertEqual(followed[3:], [FIRST, SECOND, THIRD])
        self.assertEqual(len(data["history"][FIRST]), 2)

    def test_never_more_than_twelve_stations(self) -> None:
        data: Any = None
        for step in range(8):
            stations = [
                entry(number, e5=1.5 if (number - 1) // 3 == step else 1.9)
                for number in range(1, 31)
            ]
            data = self.run_with(data, 600, *stations)
        self.assertEqual(len(data["history"]), 12)
        newest = [station_id(number) for number in (22, 23, 24)]
        self.assertEqual(list(data["history"])[:3], newest)

    def test_station_that_is_no_longer_listed_loses_its_history(self) -> None:
        data = self.run_with(None, 0, entry(1), entry(2))
        data = self.run_with(data, 600, entry(2))
        self.assertEqual(list(data["history"]), [SECOND])

    def test_history_survives_a_failed_fetch_and_the_way_through_json(self) -> None:
        data = self.run_with(None, 0, entry(1))
        before = json.loads(json.dumps(data["history"]))
        self.net.answer = 500
        failed = self.fetch(self.later(data, 600))["data"]
        self.assertEqual(failed["history"], before)
        data = self.run_with(failed, 600, entry(1, e5=1.769))
        self.assertEqual(len(data["history"][FIRST]), 2)

    def test_history_survives_a_restart_through_what_the_service_keeps(self) -> None:
        first = self.fetch()
        self.assertEqual(first["keep"], {"history": first["data"]["history"], "seen": self.now})
        kept = self.later(first["keep"], 600)
        self.net.answer = support.listing([entry(2, e5=1.769), entry(3)])
        data = self.fetch(None, kept=kept)["data"]
        self.assertEqual(data["history"][SECOND][0], first["data"]["history"][SECOND][0])
        self.assertEqual(data["history"][SECOND][1], [self.now, 1.769, 1.699, 1.599])
        for unusable in ({}, {"history": "x"}, "x", [1]):
            self.assertEqual(len(self.fetch(None, kept=unusable)["data"]["history"][SECOND]), 1)

    def test_fresh_prices_handed_back_keep_nothing_anew(self) -> None:
        first = self.fetch()["data"]
        self.assertNotIn("keep", self.fetch(self.later(first, 100)))
        self.net.answer = 500
        failed = self.fetch(self.later(first, 600))
        self.assertEqual(failed["keep"], {"history": first["history"], "seen": first["fetched"]})

    def test_a_long_pause_is_noted_as_a_gap(self) -> None:
        start = self.now
        data = self.run_with(None, 0, entry(1))
        data = self.run_with(data, history.GAP_S - 1, entry(1))
        self.assertEqual(len(data["history"][FIRST]), 1, "a short pause is no gap")
        seen = self.now
        data = self.run_with(data, history.GAP_S, entry(1))
        prices = [1.759, 1.699, 1.599]
        expected = [[start, *prices], [seen + 1, *history.GAP], [self.now, *prices]]
        self.assertEqual(data["history"][FIRST], expected, "the same price, but not seen meanwhile")

    def test_failed_fetches_note_the_gap_when_it_begins(self) -> None:
        start = self.now
        data = self.run_with(None, 0, entry(1))
        self.net.answer = 500
        failed = self.fetch(self.later(data, history.GAP_S - 300))["data"]
        self.assertEqual(failed["history"], data["history"], "no gap yet")
        failed = self.fetch(self.later(failed, 600))["data"]
        self.assertEqual(failed["history"][FIRST][-1], [start + 1, *history.GAP])
        failed = self.fetch(self.later(failed, 600))["data"]
        self.assertEqual(len(failed["history"][FIRST]), 2, "one gap only")
        data = self.run_with(failed, 600, entry(1))
        self.assertEqual(
            [point[0] for point in data["history"][FIRST]], [start, start + 1, self.now]
        )

    def test_a_restart_after_a_long_pause_shows_the_gap(self) -> None:
        first = self.fetch()
        seen = self.now
        kept = self.later(first["keep"], history.GAP_S - 1)
        self.net.answer = support.listing([entry(2), entry(3)])
        soon = self.fetch(None, kept=kept)["data"]
        gaps = [point for point in soon["history"][SECOND] if point[1:] == history.GAP]
        self.assertEqual(gaps, [], "a short restart is no gap")
        kept = self.later(first["keep"], 1)
        late = self.fetch(None, kept=kept)["data"]
        self.assertEqual(late["history"][SECOND][1], [seen + 1, *history.GAP])
        older = self.later({"history": first["keep"]["history"]}, 600)  # kept without `seen`
        data = self.fetch(None, kept=older)["data"]
        self.assertEqual(
            data["history"][SECOND][1], [seen + 1, *history.GAP], "after the last point"
        )

    def test_points_from_the_future_are_dropped(self) -> None:
        data = self.run_with(None, 0, entry(1))
        data = self.run_with(data, -HOUR_S, entry(1))
        self.assertEqual(data["history"][FIRST], [[self.now, 1.759, 1.699, 1.599]])

    def test_damaged_history_is_not_trusted(self) -> None:
        good = [[100, 1.7, None, 1.5], [200, 1.71, None, 1.5]]
        damaged: dict[Any, Any] = {
            FIRST: [*good, [150, 1.7, 1.6, 1.5], [300, 9.0, 1.6, 1.5], [400, 1.7], "x", None],
            SECOND: "points",
            THIRD: [[True, 1.7, 1.6, 1.5], [1.5, 1.7, 1.6, 1.5], [-4, 1.7, 1.6, 1.5]],
            "../etc": good,
            7: good,
        }
        self.assertEqual(history.kept(damaged), {FIRST: good})
        no_histories: tuple[Any, ...] = (None, [], "x", 3)
        for previous in no_histories:
            self.assertEqual(history.kept(previous), {})
        many = {station_id(number): good for number in range(1, 40)}
        self.assertEqual(len(history.kept(many)), 12)
