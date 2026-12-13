"""The fuel plugin as the service sees it: shape, setup, how often it asks, failing source."""

from __future__ import annotations

import json
import os
from typing import Any
from unittest import mock

from plugins.fuel.tests import support
from plugins.fuel.tests.support import KEY, LIST, entry, station_id
from tests.lib import plugin_testing

NUMBER = (int, float)
PRICE = (float, type(None))
STATION_TYPES: dict[str, tuple[type, ...]] = {
    "id": (str,),
    "brand": (str,),
    "name": (str,),
    "street": (str,),
    "post_code": (str,),
    "place": (str,),
    "distance_km": (float,),
    "open": (bool,),
    "e5": PRICE,
    "e10": PRICE,
    "diesel": PRICE,
}
DATA_KEYS = {"place", "radius_km", "stations", "history", "fetched", "asked", "error"}
OFFLINE = plugin_testing.offline()


class ShapeTest(support.FuelCase):
    """`data` has exactly the fields and types of the README."""

    def test_complete_shape(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data", "next_s", "keep"})
        data = result["data"]
        self.assertEqual(set(data), DATA_KEYS)
        self.assertEqual(result["keep"], {"history": data["history"], "seen": data["fetched"]})
        self.assertEqual(data["place"], {"lat": 52.52, "lon": 13.405})
        self.assertEqual(data["radius_km"], 5)
        self.assertEqual((data["fetched"], data["asked"]), (self.now, self.now))
        self.assertIsNone(data["error"])
        self.assertEqual(len(data["stations"]), 6)
        for station in data["stations"]:
            self.assertEqual(set(station), set(STATION_TYPES))
            for key, types in STATION_TYPES.items():
                self.assertIsInstance(station[key], types, key)

    def test_values_of_a_station(self) -> None:
        self.assertEqual(
            self.fetch()["data"]["stations"][0],
            {
                "id": station_id(1),
                "brand": "NORDTANK",
                "name": "Nordtank Berlin Mitte",
                "street": "Beispielallee 12",
                "post_code": "10115",
                "place": "Berlin",
                "distance_km": 0.8,
                "open": True,
                "e5": 1.739,
                "e10": 1.679,
                "diesel": 1.589,
            },
        )

    def test_closed_stations_and_missing_fuels_stay(self) -> None:
        stations = self.fetch()["data"]["stations"]
        self.assertEqual((stations[3]["open"], stations[3]["e10"]), (False, None))
        self.assertEqual((stations[4]["e5"], stations[4]["diesel"]), (None, 1.599))

    def test_address_of_the_source(self) -> None:
        self.fetch(radius_km=7, place={"name": "x", "lat": 52.5200049, "lon": 13.4})
        query = "lat=52.52000&lng=13.40000&rad=7&sort=dist&type=all"
        self.assertEqual(self.net.requests, [f"{LIST}?{query}&apikey={KEY}"])

    def test_address_can_be_redirected(self) -> None:
        with mock.patch.dict(os.environ, {"ALUDRA_TANKERKOENIG": "http://127.0.0.1:1/tk"}):
            self.fetch()
        self.assertTrue(self.net.requests[0].startswith("http://127.0.0.1:1/tk/list.php?lat="))

    def test_no_station_within_the_radius(self) -> None:
        self.net.answer = support.listing([])
        result = self.fetch()
        self.assertEqual(result["data"]["stations"], [])
        self.assertEqual(result["data"]["history"], {})
        self.assertIsNone(result["data"]["error"])
        self.assertEqual(result["data"]["fetched"], self.now)

    def test_only_the_nearest_fifty_and_the_favourite_are_kept(self) -> None:
        self.net.answer = support.listing([entry(number) for number in range(80, 0, -1)])
        favourite = {"value": station_id(77), "label": "x"}
        stations = self.fetch(favourite=favourite, radius_km=25)["data"]["stations"]
        ids = [station["id"] for station in stations]
        self.assertEqual(ids, [station_id(number) for number in (*range(1, 51), 77)])

    def test_data_stays_far_below_the_limit_of_the_service(self) -> None:
        long = {"name": "N" * 500, "brand": "B" * 500, "street": "S" * 500, "place": "P" * 500}
        stations = [entry(number, **long, houseNumber="1" * 500) for number in range(1, 300)]
        self.net.answer = support.listing(stations)
        data = self.fetch(radius_km=25)["data"]
        self.assertEqual(len(data["stations"]), 50)
        # The fullest history there can be: twelve stations with 96 changes of price each.
        times = range(self.now - 96 * 600, self.now, 600)
        full = [[at, 1.009, 1.019, 1.029] for at in times]
        data["history"] = {station_id(number): full for number in range(1, 13)}
        result = self.fetch(self.later(data, 600), radius_km=25)
        data = result["data"]
        self.assertEqual(len(data["history"]), 12)
        self.assertTrue(all(len(points) == 96 for points in data["history"].values()))
        # What the service keeps across restarts is limited to 64 kB.
        self.assertLess(len(json.dumps(result["keep"])), 50_000)
        self.assertEqual(data["history"][station_id(12)][-1], [self.now, 1.759, 1.699, 1.599])
        self.assertLess(len(json.dumps(data, ensure_ascii=False).encode()), 80_000)


class SetupTest(support.FuelCase):
    """Without key or without place the plugin says what is missing and asks nobody."""

    def test_no_key(self) -> None:
        expected = {"setup": "key"}
        self.assertEqual(self.fetch(key=""), expected)
        self.assertEqual(self.fetch(key="", place=None), expected)
        self.assertEqual(self.net.requests, [])

    def test_no_place(self) -> None:
        expected = {"setup": "place"}
        places: tuple[Any, ...] = (None, {}, {"lat": 52.5}, {"lat": "52.5", "lon": 13.4})
        places += ({"lat": 91, "lon": 13.4}, {"lat": 52.5, "lon": True}, "Berlin")
        for place in places:
            with self.subTest(place=place):
                self.assertEqual(self.fetch(place=place), expected)
        self.assertEqual(self.net.requests, [])

    def test_radius_outside_the_bounds_becomes_the_default(self) -> None:
        for radius in (0, 26, -3, "5", None, True, float("nan")):
            with self.subTest(radius=radius):
                self.assertEqual(self.fetch(radius_km=radius)["data"]["radius_km"], 5)
                self.assertIn("&rad=5&", self.net.requests[0])
        self.assertEqual(self.fetch(radius_km=25)["data"]["radius_km"], 25)
        self.assertEqual(self.fetch(radius_km=1)["data"]["radius_km"], 1)


class PaceTest(support.FuelCase):
    """The source is asked every ten minutes at a random second. The service keeps the minute."""

    def test_next_request_after_ten_minutes_and_a_random_part(self) -> None:
        self.assertEqual(self.fetch()["next_s"], 600)
        self.jitter = 97
        self.assertEqual(self.fetch()["next_s"], 697)

    def test_fresh_prices_are_not_fetched_again(self) -> None:
        first = self.fetch()
        second = self.fetch(self.later(first["data"], 500))
        self.assertEqual(self.net.requests, [])
        self.assertEqual(second, {"data": first["data"], "next_s": 100})

    def test_prices_are_due_one_minute_before_their_interval(self) -> None:
        first = self.fetch()["data"]
        second = self.fetch(self.later(first, 540))["data"]
        self.assertEqual(len(self.net.requests), 1)
        self.assertEqual(second["fetched"], self.now)

    def test_clock_set_back_counts_as_due(self) -> None:
        first = self.fetch()["data"]
        self.fetch(self.later(first, -5000))
        self.assertEqual(len(self.net.requests), 1)

    def test_another_fuel_order_or_favourite_asks_nobody(self) -> None:
        first = self.fetch()["data"]
        favourite = {"value": station_id(3), "label": "x"}
        second = self.fetch(self.later(first, 90), fuel="diesel", sort="distance")
        third = self.fetch(self.later(first, 90), favourite=favourite)
        self.assertEqual(self.net.requests, [])
        self.assertEqual((second["data"], third["data"]), (first, first))

    def test_changed_settings_ask_at_once(self) -> None:
        # That this happens once a minute at most is `min_gap_s`, kept by the service.
        first = self.fetch()["data"]
        second = self.fetch(self.later(first, 20), changed=True, radius_km=6)["data"]
        self.assertEqual(len(self.net.requests), 1)
        self.assertEqual(second["radius_km"], 6)

    def test_another_place_or_radius_is_due_without_being_told(self) -> None:
        first = self.fetch()["data"]
        self.fetch(self.later(first, 100), radius_km=9)
        self.assertEqual(len(self.net.requests), 1)
        self.fetch(self.later(first, 100), place={"lat": 48.1, "lon": 11.6})
        self.assertEqual(len(self.net.requests), 1)

    def test_changed_key_asks_after_a_refusal(self) -> None:
        refused = self.fetch(key="another")
        self.assertEqual(refused["data"]["error"], "key_rejected")
        self.assertEqual(self.fetch(self.later(refused["data"], 900))["next_s"], 2700)
        self.assertEqual(self.net.requests, [])
        accepted = self.fetch(self.later(refused["data"], 0), changed=True)["data"]
        self.assertEqual((accepted["error"], len(accepted["stations"])), (None, 6))


class FailureTest(support.FuelCase):
    """A source that fails never raises: the last prices stay while they are fresh."""

    def assert_failure(self, answer: Any, error: str, next_s: int) -> None:
        self.net.answer = support.invented("list.json")
        first = self.fetch()["data"]
        self.net.answer = answer
        result = self.fetch(self.later(first, 600))
        data = result["data"]
        self.assertEqual(set(data), DATA_KEYS)
        self.assertEqual((data["error"], result["next_s"]), (error, next_s))
        self.assertEqual((data["stations"], data["history"]), (first["stations"], first["history"]))
        self.assertEqual((data["fetched"], data["asked"]), (first["fetched"], self.now))
        self.assertNotIn("incomplete", result)

    def test_key_refused_by_the_source(self) -> None:
        self.assert_failure(support.invented("refused-key.json"), "key_rejected", 3600)
        self.assert_failure(401, "key_rejected", 3600)
        self.assert_failure(403, "key_rejected", 3600)

    def test_request_refused_by_the_source(self) -> None:
        self.assert_failure(support.invented("refused.json"), "refused", 3600)
        self.assert_failure(429, "refused", 3600)
        self.assert_failure(b'{"ok": "true", "stations": []}', "refused", 3600)

    def test_source_not_available(self) -> None:
        answers: tuple[Any, ...] = (OFFLINE, TimeoutError(), 500, b"<html>", b"[]", b"")
        answers += (
            b'{"ok": true}',
            b'{"ok": true, "stations": {}}',
            b'{"ok": true, "stations": 3}',
        )
        for answer in answers:
            with self.subTest(answer=answer):
                self.assert_failure(answer, "unavailable", 600)

    def test_first_request_fails(self) -> None:
        self.net.answer = OFFLINE
        data = self.fetch()["data"]
        self.assertEqual((data["stations"], data["history"], data["fetched"]), ([], {}, None))
        self.assertEqual((data["error"], data["asked"]), ("unavailable", self.now))

    def test_old_prices_are_not_kept(self) -> None:
        data = self.fetch()["data"]
        self.net.answer = 500
        for _ in range(11):
            data = self.fetch(self.later(data, 600))["data"]
            self.assertEqual(len(data["stations"]), 6)
        data = self.fetch(self.later(data, 600))["data"]
        self.assertEqual((data["stations"], data["fetched"]), ([], None))
        self.assertEqual(len(data["history"]), 3, "the course of the prices is kept")

    def test_prices_of_another_place_are_not_kept(self) -> None:
        first = self.fetch()["data"]
        self.net.answer = 500
        data = self.fetch(self.later(first, 100), place={"lat": 48.1, "lon": 11.6})["data"]
        self.assertEqual((data["stations"], data["place"]), ([], {"lat": 48.1, "lon": 11.6}))

    def test_message_of_the_source_is_logged_without_the_key(self) -> None:
        self.net.answer = json.dumps({"ok": False, "message": f"bad {KEY}\n" + "x" * 500}).encode()
        with mock.patch("builtins.print") as printed:
            self.fetch()
        line = printed.call_args.args[0]
        self.assertNotIn(KEY, line)
        self.assertNotIn("\n", line)
        self.assertLess(len(line), 170)

    def test_recovers_after_a_failure(self) -> None:
        first = self.fetch()["data"]
        self.net.answer = 500
        failed = self.fetch(self.later(first, 600))["data"]
        self.net.answer = support.invented("list.json")
        data = self.fetch(self.later(failed, 600))["data"]
        self.assertEqual((data["error"], data["fetched"]), (None, self.now))
