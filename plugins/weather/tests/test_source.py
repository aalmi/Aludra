"""Tests of the data part of the plugin `weather` with recorded answers of Open-Meteo."""

from __future__ import annotations

import copy
import json
import os
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from frame_kit import net

from plugins.weather import open_meteo, source

DATA = Path(__file__).parent / "data"
PLUGIN = Path(__file__).parent.parent
BERLIN = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
NOW = 1795616100  # 2026-11-25 15:15 in Berlin, the moment the answers were recorded
FIRST_HOUR = 1795615200  # 2026-11-25 15:00 in Berlin
SUNRISE = 1795589097  # 2026-11-25 07:44:57 in Berlin
SUNSET = 1795618921  # 2026-11-25 16:02:01 in Berlin
MOON_PHASE_DEG = 191.5  # at noon: just past full moon
CURRENT = {"temperature_c": 1.4, "code": 3, "is_day": True}
WIND = {"wind_speed_kmh": 14.8, "wind_direction_deg": 247.0}
DATA_KEYS = {
    "place",
    "current",
    "days",
    "hours",
    "uv_index_max",
    "sun",
    "moon_phase_deg",
    "air",
    "fetched",
    "error",
}


def recorded(name: str) -> Any:
    """Return a recorded answer of the source."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class FakeSource:
    """Stands in for the network: answers by address and counts the requests."""

    def __init__(self) -> None:
        self.forecast: Any = recorded("forecast.json")
        self.air: Any = recorded("air.json")
        self.requests: list[str] = []
        self.timeouts: list[float] = []

    def get_json(self, url: str, *, timeout_s: float = net.TIMEOUT_S) -> Any:
        self.requests.append(url)
        self.timeouts.append(timeout_s)
        answer = self.air if url.startswith(open_meteo.AIR_URL) else self.forecast
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)

    def count(self, base: str) -> int:
        return sum(url.startswith(base + "?") for url in self.requests)


class SourceTest(unittest.TestCase):
    """Base: a fixed clock and a fake network."""

    def setUp(self) -> None:
        self.fake = FakeSource()
        self.now = NOW
        # The day of sunrise and sunset is the one of the device.
        self.addCleanup(time.tzset)
        for patch in (
            mock.patch.object(net, "get_json", self.fake.get_json),
            mock.patch.object(time, "time", lambda: float(self.now)),
            mock.patch.dict(os.environ),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("ALUDRA_WEATHER", None)
        os.environ.pop("ALUDRA_AIR", None)
        os.environ["TZ"] = "Europe/Berlin"
        time.tzset()

    def fetch(self, previous: Any = None, place: Any = BERLIN) -> dict[str, Any]:
        return source.fetch(
            {
                "settings": {"unit": "celsius"},
                "context": {"place": place},
                "previous": previous,
                "changed": False,
                "files_dir": "",
            }
        )


class GoodCase(SourceTest):
    """Both sources answer."""

    def test_complete_shape_of_the_readme(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data", "next_s"})
        data = result["data"]
        self.assertEqual(set(data), DATA_KEYS)
        self.assertEqual(data["place"], {"lat": 52.52, "lon": 13.405})
        self.assertEqual(data["current"], {**CURRENT, **WIND})
        self.assertEqual(data["sun"], {"rise": SUNRISE, "set": SUNSET})
        self.assertEqual(data["moon_phase_deg"], MOON_PHASE_DEG)
        self.assertEqual(len(data["days"]), 7)
        self.assertEqual(
            data["days"][0], {"date": "2026-11-25", "code": 61, "min_c": -0.5, "max_c": 1.9}
        )
        for day in data["days"]:
            self.assertEqual(set(day), {"date", "code", "min_c", "max_c"})
            self.assertRegex(day["date"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertIs(type(day["code"]), int)
            self.assertIsInstance(day["min_c"], float)
            self.assertIsInstance(day["max_c"], float)
        self.assertEqual(len(data["hours"]), 10)
        for hour in data["hours"]:
            self.assertEqual(set(hour), {"time", "hour", "temperature_c", "code", "is_day"})
            self.assertIs(type(hour["time"]), int)
            self.assertIs(type(hour["hour"]), int)
            self.assertIsInstance(hour["temperature_c"], float)
            self.assertIs(type(hour["code"]), int)
            self.assertIs(type(hour["is_day"]), bool)
        self.assertEqual(data["uv_index_max"], 1.2)
        self.assertEqual(data["air"], {"european_aqi": 19, "pollen": []})
        self.assertEqual(data["fetched"], {"forecast": NOW, "air": NOW})
        self.assertIsNone(data["error"])
        json.dumps(data)

    def test_both_requests_end_before_the_service_ends_the_run(self) -> None:
        # The service ends a run after 30 s and keeps nothing of it. A few seconds go to
        # starting the data part on the tablet.
        self.fetch()
        self.assertEqual(len(self.fake.timeouts), 2)
        self.assertLessEqual(sum(self.fake.timeouts), 25)

    def test_hours_carry_local_hour_and_unix_time(self) -> None:
        hours = self.fetch()["data"]["hours"]
        self.assertEqual(
            hours[0],
            {"time": FIRST_HOUR, "hour": 15, "temperature_c": 1.5, "code": 3, "is_day": True},
        )
        self.assertEqual([hour["hour"] for hour in hours], [15, 16, 17, 18, 19, 20, 21, 22, 23, 0])
        self.assertEqual(
            [hour["time"] for hour in hours], [FIRST_HOUR + 3600 * i for i in range(10)]
        )
        self.assertFalse(hours[2]["is_day"])

    def test_missing_zone_and_utc_offset_count_as_zero(self) -> None:
        del self.fake.forecast["utc_offset_seconds"], self.fake.forecast["timezone"]
        self.assertEqual(self.fetch()["data"]["hours"][0]["time"], FIRST_HOUR + 3600)

    def test_addresses_keep_the_query_of_the_first_service(self) -> None:
        self.fetch()
        self.assertEqual(
            self.fake.requests,
            [
                "https://api.open-meteo.com/v1/forecast?latitude=52.52&longitude=13.405"
                "&current=temperature_2m,weather_code,is_day,wind_speed_10m,wind_direction_10m"
                "&daily=weather_code,temperature_2m_max,temperature_2m_min,uv_index_max"
                "&hourly=temperature_2m,weather_code,is_day&forecast_hours=10"
                "&timezone=auto&forecast_days=7",
                "https://air-quality-api.open-meteo.com/v1/air-quality?latitude=52.52"
                "&longitude=13.405&timezone=auto&current=european_aqi,alder_pollen,"
                "birch_pollen,grass_pollen,mugwort_pollen,olive_pollen,ragweed_pollen",
            ],
        )

    def test_environment_redirects_both_sources(self) -> None:
        os.environ["ALUDRA_WEATHER"] = "http://127.0.0.1:9/wetter"
        os.environ["ALUDRA_AIR"] = "http://127.0.0.1:9/luft"
        self.fetch()
        self.assertTrue(self.fake.requests[0].startswith("http://127.0.0.1:9/wetter?latitude="))
        self.assertTrue(self.fake.requests[1].startswith("http://127.0.0.1:9/luft?latitude="))

    def test_pollen_above_zero_strongest_first(self) -> None:
        self.fake.air["current"].update(
            {"birch_pollen": 0.4, "grass_pollen": 12, "alder_pollen": None, "olive_pollen": "3"}
        )
        self.assertEqual(
            self.fetch()["data"]["air"]["pollen"],
            [{"kind": "grass", "grains_m3": 12.0}, {"kind": "birch", "grains_m3": 0.4}],
        )
        self.assertIsInstance(self.fetch()["data"]["air"]["pollen"][0]["grains_m3"], float)


class Setup(SourceTest):
    """Without a place there is nothing to fetch."""

    def test_no_place(self) -> None:
        self.assertEqual(self.fetch(place=None), {"setup": "place"})
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(
            set(description["messages"]["place"]),
            {"de", "en", "es", "it", "fr", "ar"},
            "the service shows it",
        )
        self.assertEqual(self.fake.requests, [])

    def test_place_without_usable_coordinates(self) -> None:
        for place in ({"name": "x"}, {"lat": "52", "lon": 13}, {"lat": 91, "lon": 0}, "Berlin"):
            self.assertEqual(set(self.fetch(place=place)), {"setup"})
        self.assertEqual(self.fake.requests, [])


class FailingSources(SourceTest):
    """A source that fails keeps its last value. The other one is not affected."""

    def test_forecast_fails_without_previous(self) -> None:
        self.fake.forecast = net.FetchError("no network", offline=True)
        with self.assertRaises(net.FetchError):
            self.fetch()
        self.assertEqual(self.fake.count(open_meteo.AIR_URL), 0)

    def test_forecast_fails_with_previous(self) -> None:
        previous = self.fetch()["data"]
        self.now += 1200
        self.fake.forecast = net.FetchError("broken", status=500)
        result = self.fetch(previous)
        self.assertIs(result["incomplete"], True)
        self.assertEqual(
            result["next_s"], 1200, "the air is due in 20 minutes; the rest is retried"
        )
        for key in source.FORECAST_KEYS:
            self.assertEqual(result["data"][key], previous[key])
        self.assertEqual(result["data"]["fetched"], {"forecast": NOW, "air": NOW + 1200})

    def test_air_fails_without_previous(self) -> None:
        self.fake.air = net.FetchError("no network", offline=True)
        result = self.fetch()
        self.assertIs(result["incomplete"], True)
        self.assertEqual(result["next_s"], 1200)
        self.assertIsNone(result["data"]["air"])
        self.assertEqual(result["data"]["fetched"], {"forecast": NOW, "air": None})
        self.assertEqual(result["data"]["current"]["code"], 3)

    def test_air_fails_with_previous(self) -> None:
        previous = self.fetch()["data"]
        self.now += 1200
        self.fake.air = net.FetchError("no network", offline=True)
        result = self.fetch(previous)
        self.assertIs(result["incomplete"], True)
        self.assertEqual(result["data"]["air"], previous["air"])
        self.assertEqual(result["data"]["fetched"], {"forecast": NOW + 1200, "air": NOW})

    def test_only_the_failed_part_is_repeated(self) -> None:
        self.fake.air = net.FetchError("no network", offline=True)
        first = self.fetch()
        self.fake.air = recorded("air.json")
        self.now += 20
        second = self.fetch(first["data"])
        self.assertNotIn("incomplete", second)
        self.assertEqual(self.fake.count(open_meteo.FORECAST_URL), 1)
        self.assertEqual(self.fake.count(open_meteo.AIR_URL), 2)
        self.assertEqual(second["data"]["fetched"], {"forecast": NOW, "air": NOW + 20})
        self.assertEqual(second["next_s"], 1180)

    def test_failed_part_does_not_cut_the_growing_pauses(self) -> None:
        self.fake.air = net.FetchError("no network", offline=True)
        first = self.fetch()
        self.assertIs(first["incomplete"], True)
        self.assertEqual(first["next_s"], 1200, "not 60: the service's pauses decide when to retry")
        self.now += 1200
        second = self.fetch(first["data"])
        self.assertEqual(second["next_s"], 1200)
        self.fake.forecast = net.FetchError("no network", offline=True)
        self.now += 1200
        self.assertEqual(self.fetch(second["data"])["next_s"], 1200)


class OddAnswers(SourceTest):
    """Answers that are not what the source promises."""

    def test_html_instead_of_json(self) -> None:
        self.fake.forecast = net.FetchError("no JSON")
        with self.assertRaises(net.FetchError):
            self.fetch()

    def test_forecast_of_wrong_shape_is_a_failed_fetch(self) -> None:
        broken: list[Any] = [[], "text", {}, {"current": {}, "daily": {}}]
        without_days = recorded("forecast.json")
        without_days["daily"]["time"] = None
        without_code = recorded("forecast.json")
        without_code["current"]["weather_code"] = "cloudy"
        for answer in [*broken, without_days, without_code]:
            self.fake.forecast = answer
            with self.assertRaises(ValueError):
                self.fetch()

    def test_wrong_values_drop_only_their_entry(self) -> None:
        forecast = self.fake.forecast
        forecast["daily"]["temperature_2m_min"][1] = None
        forecast["daily"]["time"][2] = "2026-13-45"
        forecast["daily"]["weather_code"][3] = True
        forecast["daily"]["uv_index_max"][0] = "high"
        forecast["hourly"]["time"][1] = "soon"
        forecast["hourly"]["temperature_2m"][2] = 1000
        forecast["hourly"]["is_day"][3] = 2
        forecast["hourly"]["weather_code"][4] = 3.5
        data = self.fetch()["data"]
        self.assertEqual(
            [day["date"] for day in data["days"]],
            ["2026-11-25", "2026-11-29", "2026-11-30", "2026-12-01"],
        )
        self.assertEqual([hour["hour"] for hour in data["hours"]], [15, 20, 21, 22, 23, 0])
        self.assertIsNone(data["uv_index_max"])

    def test_missing_hours_and_uv_index(self) -> None:
        del self.fake.forecast["hourly"]
        del self.fake.forecast["daily"]["uv_index_max"]
        data = self.fetch()["data"]
        self.assertEqual(data["hours"], [])
        self.assertIsNone(data["uv_index_max"])
        self.assertEqual(len(data["days"]), 7)

    def test_air_of_wrong_shape_counts_as_failed(self) -> None:
        answers: list[Any] = [[], {"current": None}, {"reason": "bad request", "error": True}]
        for answer in answers:
            self.fake.air = answer
            result = self.fetch()
            self.assertIs(result["incomplete"], True)
            self.assertIsNone(result["data"]["air"])

    def test_air_index_that_is_no_number(self) -> None:
        for value in (True, "19", None, -1, float("nan")):
            self.fake.air["current"]["european_aqi"] = value
            self.assertIsNone(self.fetch()["data"]["air"]["european_aqi"])

    def test_lists_are_limited(self) -> None:
        daily, hourly = self.fake.forecast["daily"], self.fake.forecast["hourly"]
        for column in daily.values():
            column.extend(column[-1:] * 5)
        for column in hourly.values():
            column.extend(column[-1:] * 5)
        data = self.fetch()["data"]
        self.assertEqual(len(data["days"]), 7)
        self.assertEqual(len(data["hours"]), 10)


class DueLogic(SourceTest):
    """Fresh parts are reused without a request."""

    def test_fresh_parts_are_not_fetched_again(self) -> None:
        first = self.fetch()
        self.now += 600
        second = self.fetch(first["data"])
        self.assertEqual(len(self.fake.requests), 2)
        self.assertEqual(second["data"], first["data"])
        self.assertEqual(second["next_s"], 600)

    def test_next_call_after_the_refresh_time(self) -> None:
        self.assertEqual(self.fetch()["next_s"], 1200)

    def test_parts_are_fetched_from_one_minute_before_the_refresh_time(self) -> None:
        first = self.fetch()["data"]
        self.now += 1139
        self.assertEqual(self.fetch(first)["next_s"], 61)
        self.assertEqual(len(self.fake.requests), 2)
        self.now += 1
        again = self.fetch(first)
        self.assertEqual(len(self.fake.requests), 4)
        self.assertEqual(again["data"]["fetched"], {"forecast": self.now, "air": self.now})
        self.assertEqual(again["next_s"], 1200)

    def test_previous_of_another_place_does_not_count(self) -> None:
        first = self.fetch()["data"]
        self.now += 10
        hamburg = {"name": "Hamburg", "lat": 53.55, "lon": 10.0}
        second = self.fetch(first, place=hamburg)["data"]
        self.assertEqual(len(self.fake.requests), 4)
        self.assertIn("latitude=53.55&longitude=10.0&", self.fake.requests[2])
        self.assertEqual(second["place"], {"lat": 53.55, "lon": 10.0})
        self.fake.forecast = net.FetchError("no network", offline=True)
        self.now += 10
        with self.assertRaises(net.FetchError):
            self.fetch(second, place=BERLIN)

    def test_clock_set_back_fetches_again(self) -> None:
        first = self.fetch()["data"]
        self.now -= 86400
        second = self.fetch(first)
        self.assertEqual(len(self.fake.requests), 4)
        self.assertEqual(second["next_s"], 1200)

    def test_previous_of_unknown_shape_is_ignored(self) -> None:
        for previous in ("text", {"place": {"lat": 52.52, "lon": 13.405}}, {"fetched": 5}):
            self.assertEqual(self.fetch(previous)["data"]["fetched"]["forecast"], NOW)
        self.assertEqual(len(self.fake.requests), 6)


if __name__ == "__main__":
    unittest.main()
