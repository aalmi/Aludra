"""The data part of the rain plugin: shape of `data`, which source is asked, setup and failures.

The clock stands at 25 November 2026, 9:46:40 UTC: the five minutes of the radar began at
9:45, the 15 minutes of the weather model as well.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from frame_kit import net

from plugins.rain import coverage
from plugins.rain.tests import support
from tests.lib.plugin_testing import NOW, offline, run_in_starter

PLUGIN = Path(__file__).parent.parent
HOUR_BEGAN = NOW - NOW % 300
DATA_TYPES: dict[str, type] = {
    "place": dict,
    "source": str,
    "step_min": int,
    "measured": int,
    "bars": list,
    "spells": list,
    "fetched": int,
}
# A shower: dry for 15 minutes, 25 minutes of rain with 0.6, 2.4 and 1.2 mm/h, dry again.
SHOWER = [0, 0, 0, 5, 20, 20, 10, 10, 0, 0, 0, 0]


class Shape(support.RainCase):
    """`data` has exactly the fields and types of the README."""

    def test_complete_shape_with_the_radar(self) -> None:
        self.radar(SHOWER)
        result = self.fetch()
        self.assertEqual(set(result), {"data"}, "with rain ahead the usual interval holds")
        data = result["data"]
        self.assertEqual({key: type(value) for key, value in data.items()}, DATA_TYPES)
        self.assertEqual(data["place"], {"lat": 52.52, "lon": 13.405})
        self.assertEqual((data["source"], data["step_min"]), ("dwd_radar", 5))
        self.assertEqual((data["measured"], data["fetched"]), (HOUR_BEGAN - 300, NOW))
        self.assertEqual(
            [bar["time"] for bar in data["bars"]], [HOUR_BEGAN + 300 * i for i in range(12)]
        )
        rates = [bar["mm_h"] for bar in data["bars"]]
        self.assertEqual(rates, [0, 0, 0, 0.6, 2.4, 2.4, 1.2, 1.2, 0, 0, 0, 0])
        spell = {"starts": HOUR_BEGAN + 900, "ends": HOUR_BEGAN + 2400, "peak_mm_h": 2.4}
        self.assertEqual(data["spells"], [spell])
        self.assertEqual(self.asked(), ["radar"])

    def test_examples_of_the_display_have_the_same_fields(self) -> None:
        recorded = {"radar.json", "forecast.json"}  # answers of the source, not examples
        examples = [
            path
            for path in sorted((PLUGIN / "tests/data").glob("*.json"))
            if path.name not in recorded
        ]
        self.assertTrue(examples, "the display has examples to compare")
        for example in examples:
            content = json.loads(example.read_text(encoding="utf-8"))
            self.assertEqual(set(content), set(DATA_TYPES), example.name)
            for bar in content["bars"]:
                self.assertEqual(set(bar), {"time", "mm_h"}, example.name)
            for spell in content["spells"]:
                self.assertEqual(set(spell), {"starts", "ends", "peak_mm_h"}, example.name)

    def test_request_names_place_hour_and_a_small_box(self) -> None:
        self.fetch()
        url = self.network.requests[0]
        self.assertIn("lat=52.52&lon=13.405&distance=1000&format=plain", url)
        self.assertIn("&date=2026-11-25T09:50:00Z&last_date=2026-11-25T10:45:00Z", url)
        self.assertEqual(self.network.headers, [{}], "the kit asks for a packed answer itself")

    def test_radar_and_model_end_before_the_service_ends_the_run(self) -> None:
        # The service ends a run after 30 s and keeps nothing of it. A few seconds go to
        # starting the data part on the tablet.
        self.radar(500)
        self.fetch()
        self.assertEqual(self.asked(), ["radar", "forecast"])
        timeouts = [timeout_s for _, timeout_s, _ in self.network.options]
        self.assertLessEqual(sum(timeouts), 25)

    def test_dry_hour_asks_again_later(self) -> None:
        result = self.fetch()
        self.assertEqual(result["next_s"], 600)
        self.assertEqual(result["data"]["spells"], [])
        self.assertEqual(len(result["data"]["bars"]), 12)


class Recorded(support.RainCase):
    """The answers the real sources gave for Berlin are read as they came."""

    def test_recorded_radar_answer(self) -> None:
        self.now = support.RECORDED_RADAR_AT
        self.radar(support.recorded("radar.json"))
        data = self.data()
        self.assertEqual((data["source"], len(data["bars"]), data["spells"]), ("dwd_radar", 12, []))
        self.assertEqual(data["bars"][0], {"time": 1_795_654_800, "mm_h": 0.0})
        self.assertEqual(data["measured"], 1_795_654_500, "the run of 0:55 UTC")

    def test_recorded_forecast_answer(self) -> None:
        self.now = support.RECORDED_FORECAST_AT
        self.forecast(support.recorded("forecast.json"))
        data = self.data(context={"place": support.VIENNA})
        self.assertEqual((data["source"], data["step_min"]), ("open_meteo", 15))
        self.assertEqual(data["bars"][0], {"time": 1_795_654_800, "mm_h": 0.0})
        self.assertEqual(len(data["bars"]), 4)


class OutsideTheRadar(support.RainCase):
    """A place no radar sees gets the coarser forecast, and `data` says so."""

    CONTEXT = {"place": support.VIENNA}  # noqa: RUF012 - read only

    def test_weather_model_in_steps_of_15_minutes(self) -> None:
        self.forecast([0.0, 0.3, 1.1, 0.2, 9.9])
        data = self.data()
        self.assertEqual(self.asked(), ["forecast"], "the radar is not asked at all")
        self.assertEqual((data["source"], data["step_min"]), ("open_meteo", 15))
        self.assertIsNone(data["measured"])
        self.assertEqual([bar["time"] - HOUR_BEGAN for bar in data["bars"]], [0, 900, 1800, 2700])
        self.assertEqual([bar["mm_h"] for bar in data["bars"]], [0, 1.2, 4.4, 0.8])
        spell = {"starts": HOUR_BEGAN + 900, "ends": None, "peak_mm_h": 4.4}
        self.assertEqual(data["spells"], [spell])
        self.assertIn(
            "latitude=48.21&longitude=16.37&minutely_15=precipitation", self.network.requests[0]
        )

    def test_source_down_is_a_failed_fetch(self) -> None:
        for answer in (500, 429, offline()):
            self.forecast(answer)
            with self.assertRaises(net.FetchError):
                self.fetch()

    def test_unusable_answers_are_a_failed_fetch(self) -> None:
        good = support.forecast_answer(self.now, [0.0] * 5)
        short = support.forecast_answer(self.now, [0.0] * 3)
        early = support.forecast_answer(self.now - 3600, [0.0] * 5)
        odd: list[Any] = [[], {}, {"minutely_15": []}, {"minutely_15": {"time": 5}}, short, early]
        wrong_values = (-0.1, 100.1, "0.2", None, True, float("nan"))
        odd += [
            support.forecast_answer(self.now, [0.0, wrong, 0.0, 0.0, 0.0]) for wrong in wrong_values
        ]
        for answer in odd:
            self.forecast(answer)
            with self.assertRaises(ValueError, msg=str(answer)[:80]):
                self.fetch()
        self.forecast(good)
        self.assertEqual(len(self.data()["bars"]), 4)
        self.forecast(b"<html>busy</html>")
        with self.assertRaises(net.FetchError):
            self.fetch()

    def test_a_wrong_value_after_the_hour_does_no_harm(self) -> None:
        self.forecast([0.0, 0.0, 0.0, 0.0, "x"])
        self.assertEqual(self.data()["spells"], [])


class RadarUnusable(support.RainCase):
    """When the radar gives nothing usable, the weather model steps in."""

    def expect_weather_model(self, why: str) -> None:
        self.forecast([0.5, 0.0, 0.0, 0.0, 0.0])
        data = self.data()
        self.assertEqual(self.asked(), ["radar", "forecast"], why)
        self.assertEqual((data["source"], data["bars"][0]["mm_h"]), ("open_meteo", 2.0), why)

    def test_radar_down(self) -> None:
        for answer in (500, 404, offline(), b"not json"):
            self.radar(answer)
            self.expect_weather_model(str(answer))

    def test_answers_of_another_shape(self) -> None:
        odd: list[Any] = [[], {}, {"radar": "none"}, {"radar": []}, {"radar": [5, None]}]
        for answer in odd:
            self.radar(answer)
            self.expect_weather_model(str(answer))

    def test_a_frame_missing_or_unreadable(self) -> None:
        self.radar(support.DRY[:11])
        self.expect_weather_model("eleven frames")
        for field, value in (
            ("timestamp", "soon"),
            ("timestamp", "2026-11-25T09:50:00"),
            ("timestamp", 1_795_600_200),
            ("source", "RADARCOMP::RV::"),
            ("source", None),
            ("precipitation_5", "AAAA"),
            ("precipitation_5", [[4096, -1], ["3", True, 0.5, None]]),
            ("precipitation_5", []),
        ):
            answer = support.radar_answer(self.now, support.DRY)
            answer["radar"][0][field] = value
            self.radar(answer)
            self.expect_weather_model(f"{field}={value}")

    def test_an_old_measurement_is_no_forecast_of_now(self) -> None:
        self.radar(support.DRY, run_before_s=1200)
        self.expect_weather_model("measured 21 minutes and 40 seconds ago")
        self.radar(support.DRY, run_before_s=900)
        self.assertEqual(self.data()["source"], "dwd_radar", "16 minutes and 40 seconds is fine")

    def test_measured_frames_mean_the_clock_of_the_device_is_behind(self) -> None:
        self.radar(support.DRY, run_before_s=-600)
        self.expect_weather_model("frames from before their run")

    def test_both_sources_down_is_a_failed_fetch(self) -> None:
        self.radar(503)
        self.forecast(503)
        with self.assertRaises(net.FetchError):
            self.fetch()
        self.assertEqual(self.asked(), ["radar", "forecast"])


class Pixels(support.RainCase):
    """Of the pixels around the place the largest usable one counts."""

    def test_the_largest_pixel_around_the_place_counts(self) -> None:
        near = [[0, 0, 25], [0, 0, 0], [0, 0, 0]]
        marked = [[10692, 0, 0], [0, 50, 0], [0, 0, 4095]]
        self.radar([near, marked, *support.DRY[2:]])
        rates = [bar["mm_h"] for bar in self.data()["bars"][:3]]
        self.assertEqual(rates, [3.0, 491.4, 0.0], "a mark for no data is not rain")


class Place(support.RainCase):
    """Without a usable place the plugin says what is missing and asks nobody."""

    def test_no_place_is_setup(self) -> None:
        sentence = {"setup": "place"}
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(
            set(description["messages"]["place"]),
            {"de", "en", "es", "it", "fr", "ar"},
            "the service shows it",
        )
        odd: list[Any] = [None, "Berlin", {}, {"lat": 52.52}, {"lat": "52.52", "lon": 13.4}]
        odd += [{"lat": 91, "lon": 13.4}, {"lat": 52.5, "lon": -180.5}, {"lat": True, "lon": 1}]
        for place in odd:
            self.assertEqual(self.fetch(context={"place": place}), sentence, str(place))
            self.assertEqual(self.network.requests, [])

    def test_radars_reach_the_borders_but_not_beyond(self) -> None:
        covered = {"Berlin": (52.52, 13.405), "Flensburg": (54.79, 9.44), "Basel": (47.56, 7.59)}
        covered.update({"Aachen": (50.78, 6.08), "Passau": (48.57, 13.46)})
        for name, (lat, lon) in covered.items():
            self.assertTrue(coverage.has_radar(lat, lon), name)
        outside = {"Wien": (48.21, 16.37), "Paris": (48.86, 2.35), "Kopenhagen": (55.68, 12.57)}
        outside.update({"Besançon": (47.24, 6.02), "Äquator": (0.0, 0.0), "Pol": (90.0, 0.0)})
        for name, (lat, lon) in outside.items():
            self.assertFalse(coverage.has_radar(lat, lon), name)
        self.assertAlmostEqual(coverage.distance_km(52.52, 13.405, 48.21, 16.37), 523.6, delta=1)
        self.assertEqual(len(coverage.RADAR_SITES), 17)


class InTheStarter(support.RainCase):
    """Once through the real starter of the service: own process, limits, no host reachable."""

    def test_setup_and_failure_as_the_service_sees_them(self) -> None:
        outcome = run_in_starter(PLUGIN, {"settings": self.SETTINGS, "context": {"place": None}})
        self.assertEqual(outcome.error, "")
        self.assertEqual(outcome.result, {"setup": "place"})

    def test_description_declares_what_the_data_part_uses(self) -> None:
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        hosts = {net.host_of(support.RADAR), net.host_of(support.FORECAST)}
        self.assertEqual(set(description["network"]), hosts)
        self.assertEqual(set(description["uses"]), {"place", "attention"})
        self.assertGreaterEqual(
            description["interval_s"], 300, "the radar is renewed every 5 minutes"
        )
        display_only = {
            entry["key"]: entry.get("display_only") for entry in description["settings"]
        }
        self.assertEqual(display_only, {"only_rain": True, "alert_min": True})
