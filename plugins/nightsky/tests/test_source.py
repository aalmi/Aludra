"""The data part of `nightsky`: shape of `data`, which source is asked when, setup and failures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from plugins.nightsky import clouds
from plugins.nightsky.tests import support
from plugins.nightsky.tests.support import (
    BERLIN,
    HOUR_S,
    ORDINARY,
    PERSEIDS_2026,
    TROMSO,
    utc,
)
from tests.lib.plugin_testing import offline, run_in_starter

PLUGIN = Path(__file__).parent.parent
EVENING = utc(2026, 11, 26, 21)
MIDSUMMER = utc(2026, 6, 21, 13)
TOP_FIELDS = ["place", "night", "meteors", "aurora", "clouds", "upcoming", "fetched", "error"]
METEOR_TYPES: dict[str, type] = {
    "shower": str, "peak": int, "zenith_rate": int, "speed_km_s": int, "active_from": str,
    "active_until": str, "level": str, "from": int, "until": int, "azimuth_deg": int,
    "altitude_deg": int, "moonlit": bool, "alert_at": int,
}  # fmt: skip
AURORA_TYPES: dict[str, type] = {
    "level": str, "kp_max": float, "possible_kp": float, "likely_kp": float,
    "magnetic_latitude": float, "from": int, "until": int, "azimuth_deg": int, "kp": list,
    "fetched": int, "alert_at": int,
}  # fmt: skip


def example(name: str) -> dict[str, Any]:
    """Return an example `data` of the plugin."""
    found: dict[str, Any] = json.loads((PLUGIN / "tests/data" / name).read_text(encoding="utf-8"))
    return found


class Shape(support.NightCase):
    """`data` has exactly the fields and types of the README."""

    def test_ordinary_night(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data"})
        data = result["data"]
        self.assertEqual(list(data), TOP_FIELDS)
        self.assertEqual(data["place"], {"lat": 52.52, "lon": 13.405})
        self.assertEqual(data["fetched"], ORDINARY)
        self.assertIsNone(data["meteors"])
        self.assertIsNone(data["clouds"])
        self.assertIsNone(data["error"])
        self.assertEqual(data["aurora"]["level"], "unlikely")
        self.assertEqual(
            {key: data["aurora"][key] for key in ("from", "until", "alert_at")},
            {"from": None, "until": None, "alert_at": None},
        )
        self.assertEqual(len(data["upcoming"]), 4)

    def test_night_with_both(self) -> None:
        self.at(PERSEIDS_2026, kp=7)
        data = self.data()
        for key, kind in METEOR_TYPES.items():
            with self.subTest(meteors=key):
                self.assertIs(type(data["meteors"][key]), kind)
        for key, kind in AURORA_TYPES.items():
            with self.subTest(aurora=key):
                self.assertIs(type(data["aurora"][key]), kind)
        self.assertEqual(list(data["meteors"]), list(METEOR_TYPES))
        self.assertEqual(list(data["aurora"]), list(AURORA_TYPES))
        self.assertEqual(data["clouds"], {"percent": 10, "overcast": False})

    def test_examples_have_the_fields_of_the_data_part(self) -> None:
        self.at(PERSEIDS_2026, kp=7)
        data = self.data()
        for name in ("example.json", "aurora.json", "both.json", "quiet.json"):
            with self.subTest(name):
                shown = example(name)
                self.assertEqual(list(shown), TOP_FIELDS)
                self.assertEqual(list(shown["night"]), list(data["night"]))
                self.assertEqual(list(shown["night"]["moon"]), list(data["night"]["moon"]))
                for part in ("meteors", "aurora", "clouds"):
                    if shown[part] is not None:
                        self.assertEqual(list(shown[part]), list(data[part]), part)
                self.assertEqual(list(shown["upcoming"][0]), list(data["upcoming"][0]))

    def test_data_goes_through_the_starter_of_the_service(self) -> None:
        # Offline: the real starter asks real sources, and on a night of a meteor shower the
        # clouds would be asked for.
        settings = {**self.SETTINGS, "aurora": False}
        request = {"settings": settings, "context": self.CONTEXT, "online": False}
        outcome = run_in_starter(PLUGIN, request)
        self.assertEqual(outcome.error, "")
        self.assertEqual(list(support.sure(outcome.result)["data"]), TOP_FIELDS)


class Setup(support.NightCase):
    """Without a usable place the plugin asks for one and asks no source."""

    def test_no_place(self) -> None:
        for place in (None, {}, {"lat": 52.52}, {"lat": "52", "lon": 13}, {"lat": 91, "lon": 0},
                      {"lat": 0, "lon": 181}, {"lat": True, "lon": 1}):  # fmt: skip
            with self.subTest(place=place):
                result = self.fetch(context={"place": place})
                self.assertEqual(list(result), ["setup"])
                self.assertEqual(result["setup"], "place")
                self.assertEqual(self.asked(), [])


class Asking(support.NightCase):
    """Which source is asked, and only when it is needed."""

    def test_ordinary_night_asks_the_forecast_and_no_clouds(self) -> None:
        self.fetch()
        self.assertEqual(self.asked(), ["kp"])

    def test_clouds_are_asked_once_there_is_something_to_announce(self) -> None:
        self.at(PERSEIDS_2026)
        self.fetch()
        self.assertEqual(self.asked(), ["kp", "clouds"])
        self.assertIn(
            "latitude=52.52&longitude=13.405&hourly=cloud_cover", self.network.requests[1]
        )
        self.at(ORDINARY, kp=7)
        self.fetch()
        self.assertEqual(self.asked(), ["kp", "clouds"])

    def test_both_requests_end_before_the_service_ends_the_run(self) -> None:
        # The service ends a run after 30 s and keeps nothing of it. A few seconds go to
        # starting the data part on the tablet.
        self.at(PERSEIDS_2026)
        self.fetch()
        self.assertEqual(self.asked(), ["kp", "clouds"])
        timeouts = [timeout_s for _, timeout_s, _ in self.network.options]
        self.assertLessEqual(sum(timeouts), 25)

    def test_switches_keep_the_sources_unasked(self) -> None:
        self.at(PERSEIDS_2026, kp=7)
        data = self.data(settings={"aurora": False})
        self.assertEqual(self.asked(), ["clouds"])
        self.assertEqual((data["aurora"], data["error"]), (None, None))
        data = self.data(settings={"clouds": False})
        self.assertEqual(self.asked(), ["kp"])
        self.assertIsNone(data["clouds"])
        data = self.data(settings={"meteors": False, "aurora": False})
        self.assertEqual(self.asked(), [])
        self.assertEqual((data["meteors"], data["aurora"], data["clouds"]), (None, None, None))

    def test_bright_summer_night_in_the_north_asks_nobody(self) -> None:
        self.at(MIDSUMMER, kp=9)
        result = self.fetch(context={"place": TROMSO})
        data = result["data"]
        self.assertEqual(self.asked(), [])
        self.assertEqual(set(result), {"data"})
        self.assertEqual((data["night"], data["meteors"], data["aurora"]), (None, None, None))
        self.assertIsNone(data["error"])
        self.assertEqual(len(data["upcoming"]), 4)

    def test_limits_of_the_requests(self) -> None:
        self.at(PERSEIDS_2026)
        self.fetch()
        self.assertEqual([option[0] for option in self.network.options], [80_000, 20_000])


class Aurora(support.NightCase):
    """Aurora through the whole data part."""

    def test_storm_in_the_evening_is_announced_before_the_frame_rests(self) -> None:
        self.kp(2, {EVENING: 6.33, EVENING + 3 * HOUR_S: 7})
        aurora = self.data()["aurora"]
        self.assertEqual((aurora["level"], aurora["kp_max"]), ("likely", 7.0))
        self.assertEqual((aurora["from"], aurora["until"]), (EVENING, EVENING + 6 * HOUR_S))
        self.assertEqual(aurora["alert_at"], EVENING - 1800, "22:00 is before the rest: 21:30")
        self.assertEqual(aurora["fetched"], ORDINARY)

    def test_storm_after_the_frame_went_to_rest_is_announced_an_hour_before_the_rest(self) -> None:
        self.kp(2, {EVENING + 3 * HOUR_S: 7})
        aurora = self.data()["aurora"]
        self.assertEqual(aurora["from"], utc(2026, 11, 27, 0))
        self.assertEqual(aurora["alert_at"], utc(2026, 11, 26, 21), "the rest begins at 23:00")
        awake = self.data(context={"night": {"enabled": False, "from": "23:00", "until": "07:00"}})
        self.assertEqual(awake["aurora"]["alert_at"], utc(2026, 11, 26, 23, 30))

    def test_sensitivity_setting(self) -> None:
        self.kp(2, {EVENING: 5})
        levels = {
            name: self.data(settings={"sensitivity": name})["aurora"]["level"]
            for name in ("cautious", "normal", "early")
        }
        self.assertEqual(
            levels, {"cautious": "unlikely", "normal": "unlikely", "early": "possible"}
        )
        self.kp(2, {EVENING: 6})
        self.assertEqual(
            self.data(settings={"sensitivity": "cautious"})["aurora"]["level"], "unlikely"
        )
        self.assertEqual(self.data()["aurora"]["level"], "possible")

    def test_recorded_forecast_of_a_calm_night(self) -> None:
        self.now = utc(2026, 11, 26, 7, 19)
        self.answer(support.KP, support.recorded("kp.json"))
        aurora = self.data()["aurora"]
        self.assertEqual((aurora["level"], aurora["kp_max"]), ("unlikely", 5.0))
        self.assertEqual(len(aurora["kp"]), 5)


class Failures(support.NightCase):
    """A missing or broken forecast costs the aurora, never the meteors."""

    def assert_without_forecast(self, result: dict[str, Any]) -> None:
        self.assertIs(result.get("incomplete"), True)
        data = result["data"]
        self.assertEqual((data["aurora"], data["error"]), (None, "unavailable"))
        self.assertEqual(data["meteors"]["shower"], "perseids")

    def test_source_down_or_broken(self) -> None:
        self.at(PERSEIDS_2026)
        for answer in (500, 404, offline(), b"<html>", b"[]", b'{"kp": 3}', b'[{"kp": 3}]'):
            with self.subTest(answer=answer):
                self.answer(support.KP, answer)
                self.assert_without_forecast(self.fetch())

    def test_without_a_network_meteors_are_calculated_and_nobody_is_asked(self) -> None:
        self.at(PERSEIDS_2026)
        result = self.fetch(online=False)
        self.assertEqual(self.asked(), [])
        self.assert_without_forecast(result)
        self.assertIsNone(result["data"]["clouds"])
        self.assertIs(type(result["data"]["meteors"]["alert_at"]), int)

    def test_fresh_forecast_is_kept_over_a_failure(self) -> None:
        self.kp(2, {EVENING: 7})
        before = self.data()
        self.assertEqual(before["aurora"]["level"], "likely")
        for answer in (500, b"{}"):
            with self.subTest(answer=answer):
                self.answer(support.KP, answer)
                result = self.fetch(previous=self.later(before, 0))
                self.assertIs(result["incomplete"], True, "asked again soon")
                self.assertEqual(result["data"]["aurora"]["level"], "likely")
                self.assertEqual(result["data"]["aurora"]["fetched"], ORDINARY)
        kept = self.fetch(previous=self.later(before, 6 * HOUR_S), online=False)
        self.assertEqual(kept["data"]["aurora"]["level"], "likely")

    def test_old_forecast_is_dropped(self) -> None:
        self.kp(2, {EVENING: 7})
        before = self.data()
        self.answer(support.KP, 500)
        result = self.fetch(previous=self.later(before, 6 * HOUR_S + 60))
        self.assertEqual((result["data"]["aurora"], result["data"]["error"]), (None, "unavailable"))
        self.assertIs(result["incomplete"], True)

    def test_broken_previous_data_is_no_forecast(self) -> None:
        self.answer(support.KP, 500)
        for previous in ("x", {"aurora": 3}, {"aurora": {"fetched": "now", "kp": [[EVENING, 9]]}},
                         {"aurora": {"fetched": ORDINARY, "kp": "x"}},
                         {"aurora": {"fetched": ORDINARY + 60, "kp": [[EVENING, 9]]}}):  # fmt: skip
            with self.subTest(previous=previous):
                self.assertIsNone(self.fetch(previous=previous)["data"]["aurora"])


class Clouds(support.NightCase):
    """Clouds over what the night announces."""

    def test_closed_cover_is_named_as_overcast(self) -> None:
        self.at(PERSEIDS_2026, clouds=95)
        data = self.data()
        self.assertEqual(data["clouds"], {"percent": 95, "overcast": True})
        self.assertEqual(data["meteors"]["shower"], "perseids", "the display decides what to show")

    def test_limit_of_overcast(self) -> None:
        for percent, overcast in ((0, False), (79, False), (80, True), (100, True)):
            with self.subTest(percent=percent):
                self.at(PERSEIDS_2026, clouds=percent)
                self.assertIs(self.data()["clouds"]["overcast"], overcast)

    def test_only_the_hours_of_the_announcement_count(self) -> None:
        self.at(PERSEIDS_2026)
        meteors = self.data()["meteors"]
        answer = support.cloud_answer(self.now, 100)
        hours = answer["hourly"]["time"]
        answer["hourly"]["cloud_cover"] = [
            0 if hour + HOUR_S > meteors["from"] and hour < meteors["until"] else 100
            for hour in hours
        ]
        self.answer(support.CLOUDS, answer)
        self.assertEqual(self.data()["clouds"], {"percent": 0, "overcast": False})

    def test_without_a_cloud_forecast_the_night_is_announced_and_asked_again(self) -> None:
        self.at(PERSEIDS_2026)
        for answer in (500, offline(), b"{}", b'{"hourly": {"time": [1], "cloud_cover": "x"}}',
                       support.cloud_answer(self.now - 30 * 86400, 100)):  # fmt: skip
            with self.subTest(answer=answer):
                self.answer(support.CLOUDS, answer)
                result = self.fetch()
                self.assertIs(result["incomplete"], True, "asked again soon")
                self.assertIsNone(result["data"]["clouds"])
                self.assertEqual(result["data"]["meteors"]["level"], "many")

    def test_recorded_answer(self) -> None:
        cover = clouds.read_cover(support.recorded("cloud_cover.json"))
        self.assertEqual(len(cover), 48)
        self.assertEqual(cover[1795651200], 50.0)
        self.assertEqual(
            clouds.described(cover, 1795651200, 1795651200 + 2 * HOUR_S),
            {"percent": 62, "overcast": False},
        )

    def test_unusable_hours_are_left_out(self) -> None:
        answer = {"hourly": {"time": [0, 3600, "x", 10800, True, 18000, 21600],
                             "cloud_cover": [10, None, 30, 101, 50, -1, 70]}}  # fmt: skip
        self.assertEqual(clouds.read_cover(answer), {0: 10.0, 21600: 70.0})
        self.assertIsNone(clouds.described({}, 0, 3600))


class Places(support.NightCase):
    """The night is the one of the place, wherever the frame stands."""

    def test_berlin_in_november(self) -> None:
        night = self.data()["night"]
        self.assertEqual(support.local(night["sunset"]), "26.11. 16:00")
        self.assertEqual(support.local(night["dark_from"]), "26.11. 18:03")
        self.assertEqual(support.local(night["dark_until"]), "27.11. 05:44")
        self.assertEqual(support.local(night["sunrise"]), "27.11. 07:48")
        self.assertEqual(support.local(night["show_from"]), "26.11. 14:06")
        self.assertEqual(night["moon"]["illuminated_percent"], 92)
        self.assertEqual(BERLIN["lat"], 52.52)


if __name__ == "__main__":
    import unittest

    unittest.main()
