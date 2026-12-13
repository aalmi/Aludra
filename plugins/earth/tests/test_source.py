"""The data part of the earth plugin against known astronomy.

Where the sun stands at the equinoxes, the solstices and at known moments, and day, twilight and
night at known places.
"""

from __future__ import annotations

import calendar
import json
from pathlib import Path
from typing import Any

from plugins.earth import source
from tests.lib.plugin_testing import SourceCase, run_in_starter

PLUGIN = Path(__file__).parent.parent
BERLIN = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
HONOLULU = {"name": "Honolulu", "lat": 21.31, "lon": -157.86}
LONGYEARBYEN = {"name": "Longyearbyen", "lat": 78.2, "lon": 15.6}
TROMSO = {"name": "Tromsø", "lat": 69.65, "lon": 18.96}
SUNDSVALL = {"name": "Sundsvall", "lat": 62.39, "lon": 17.31}
STOCKHOLM = {"name": "Stockholm", "lat": 59.33, "lon": 18.07}
QUITO = {"name": "Quito", "lat": -0.18, "lon": -78.47}
TROPIC_DEG = 23.44
MINUTE_S = 60
HOUR_S = 3600
# The sun moves a degree of longitude in four minutes.
DEGREES_PER_HOUR = 15
# When tests/data/example.json was calculated: 24 June 2026, 10:04:36 in Berlin.
EXAMPLE_MOMENT = 1782288276


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> int:
    """Return a moment of UTC as Unix seconds."""
    return calendar.timegm((year, month, day, hour, minute, 0))


def subsolar_longitude(hour_utc: float, equation_of_time_min: float) -> float:
    """Return where it is true noon, from the time of day and the equation of time of almanacs."""
    return -DEGREES_PER_HOUR * (hour_utc - 12 + equation_of_time_min / 60)


class EarthCase(SourceCase):
    """Base: the frame stands in Berlin. `at` moves the clock and returns the `data` of then."""

    SOURCE = source
    CONTEXT = {"place": BERLIN}  # noqa: RUF012 - read only

    def at(self, moment: int, place: Any = BERLIN) -> dict[str, Any]:
        self.now = moment
        data: dict[str, Any] = self.fetch(context={"place": place})["data"]
        return data

    def kinds(self, data: dict[str, Any]) -> list[str]:
        return [event["kind"] for event in data["events"]]

    def time_of(self, data: dict[str, Any], kind: str) -> int:
        at: int = next(event["at"] for event in data["events"] if event["kind"] == kind)
        return at


class SubsolarPoint(EarthCase):
    """Where the sun is in the zenith, against the dates and the equation of time of almanacs."""

    def test_equinoxes_put_the_sun_over_the_equator(self) -> None:
        # March equinox 20 March 2026 14:46 UTC, September equinox 23 September 2026 00:05 UTC.
        march = self.at(utc(2026, 3, 20, 14, 46))["sun"]
        september = self.at(utc(2026, 9, 23, 0, 5))["sun"]
        self.assertAlmostEqual(march["lat"], 0, delta=0.02)
        self.assertAlmostEqual(september["lat"], 0, delta=0.02)
        # Equation of time: -7.4 minutes in March, +7.5 minutes in September.
        self.assertAlmostEqual(march["lon"], subsolar_longitude(14 + 46 / 60, -7.4), delta=0.15)
        self.assertAlmostEqual(september["lon"], subsolar_longitude(5 / 60, 7.5), delta=0.15)

    def test_solstices_put_the_sun_over_the_tropics(self) -> None:
        # June solstice 21 June 2026 08:24 UTC, December solstice 21 December 2026 20:50 UTC.
        june = self.at(utc(2026, 6, 21, 8, 24))["sun"]
        december = self.at(utc(2026, 12, 21, 20, 50))["sun"]
        self.assertAlmostEqual(june["lat"], TROPIC_DEG, delta=0.02)
        self.assertAlmostEqual(december["lat"], -TROPIC_DEG, delta=0.02)
        # Equation of time: -1.8 minutes in June, +1.9 minutes in December.
        self.assertAlmostEqual(june["lon"], subsolar_longitude(8.4, -1.8), delta=0.15)
        self.assertAlmostEqual(december["lon"], subsolar_longitude(20 + 50 / 60, 1.9), delta=0.15)

    def test_known_moments(self) -> None:
        # Noon of 1 January 2000 (the epoch of the formulas): equation of time -3.3 minutes,
        # declination -23.03 degrees.
        epoch = self.at(utc(2000, 1, 1, 12))["sun"]
        self.assertAlmostEqual(epoch["lat"], -23.03, delta=0.02)
        self.assertAlmostEqual(epoch["lon"], subsolar_longitude(12, -3.3), delta=0.1)
        # 25 November 2026, 12:00 UTC: equation of time +12.9 minutes, declination -20.8 degrees.
        november = self.at(utc(2026, 11, 25, 12))["sun"]
        self.assertAlmostEqual(november["lat"], -20.8, delta=0.05)
        self.assertAlmostEqual(november["lon"], subsolar_longitude(12, 12.9), delta=0.1)

    def test_sun_moves_fifteen_degrees_west_per_hour(self) -> None:
        first = self.at(utc(2026, 6, 24, 8))["sun"]
        second = self.at(utc(2026, 6, 24, 9))["sun"]
        self.assertAlmostEqual(first["lon"] - second["lon"], DEGREES_PER_HOUR, delta=0.01)
        self.assertAlmostEqual(first["lat"], second["lat"], delta=0.01)

    def test_longitude_stays_between_minus_and_plus_180(self) -> None:
        for hour in range(24):
            sun = self.at(utc(2026, 6, 24, hour))["sun"]
            self.assertTrue(-180 <= sun["lon"] <= 180, sun)
            self.assertTrue(-TROPIC_DEG <= sun["lat"] <= TROPIC_DEG, sun)


class DayAndNight(EarthCase):
    """Day, twilight and night at the place, and what happens there next."""

    def test_midsummer_day_in_berlin(self) -> None:
        # 24 June 2026: sunset in Berlin at 21:33 local time (19:33 UTC), sunrise at 04:44.
        data = self.at(utc(2026, 6, 24, 8, 9))
        self.assertEqual(data["state"], "day")
        self.assertEqual(self.kinds(data)[:4], ["set", "dusk", "dawn", "rise"])
        self.assertAlmostEqual(self.time_of(data, "set"), utc(2026, 6, 24, 19, 33), delta=MINUTE_S)
        self.assertAlmostEqual(self.time_of(data, "rise"), utc(2026, 6, 25, 2, 44), delta=MINUTE_S)
        self.assertEqual(data["place"], {"lat": 52.52, "lon": 13.405})
        self.assertEqual(data["computed"], utc(2026, 6, 24, 8, 9))

    def test_november_day_in_berlin(self) -> None:
        # 25 November 2026: sunrise 07:45, sunset 16:02 local time (CET).
        noon = self.at(utc(2026, 11, 25, 11))
        self.assertEqual(noon["state"], "day")
        self.assertAlmostEqual(self.time_of(noon, "set"), utc(2026, 11, 25, 15, 2), delta=MINUTE_S)
        midnight = self.at(utc(2026, 11, 24, 23))
        self.assertEqual(midnight["state"], "night")
        self.assertEqual(self.kinds(midnight)[:2], ["dawn", "rise"])
        self.assertAlmostEqual(
            self.time_of(midnight, "rise"), utc(2026, 11, 25, 6, 45), delta=2 * MINUTE_S
        )

    def test_state_changes_exactly_at_the_listed_events(self) -> None:
        before = self.at(utc(2026, 11, 25, 11))
        sunset, dusk = self.time_of(before, "set"), self.time_of(before, "dusk")
        self.assertEqual(self.at(sunset - 1)["state"], "day")
        self.assertEqual(self.at(sunset + 1)["state"], "twilight")
        self.assertEqual(self.at(dusk - 1)["state"], "twilight")
        self.assertEqual(self.at(dusk + 1)["state"], "night")
        # Civil twilight in Berlin at the end of November lasts about 38 minutes.
        self.assertAlmostEqual(dusk - sunset, 38 * MINUTE_S, delta=3 * MINUTE_S)

    def test_morning_twilight_leads_to_day(self) -> None:
        night = self.at(utc(2026, 11, 25, 3))
        dawn, sunrise = self.time_of(night, "dawn"), self.time_of(night, "rise")
        self.assertEqual(self.at(dawn + 1)["state"], "twilight")
        self.assertEqual(self.at(sunrise + 1)["state"], "day")

    def test_other_side_of_the_earth_has_night(self) -> None:
        # 24 June 2026, 08:09 UTC is 22:09 of the evening before in Honolulu.
        self.assertEqual(self.at(utc(2026, 6, 24, 8, 9), HONOLULU)["state"], "night")

    def test_equator_has_twelve_hours_of_day(self) -> None:
        data = self.at(utc(2026, 3, 20, 17), QUITO)
        self.assertEqual(data["state"], "day")
        following = {event["kind"]: event["at"] for event in reversed(data["events"])}
        self.assertAlmostEqual(
            abs(following["set"] - following["rise"]), 12 * HOUR_S, delta=10 * MINUTE_S
        )

    def test_events_are_ahead_in_order_and_whole_seconds(self) -> None:
        data = self.at(utc(2026, 11, 25, 11))
        times = [event["at"] for event in data["events"]]
        self.assertEqual(times, sorted(times))
        self.assertTrue(all(isinstance(at, int) for at in times))
        self.assertGreater(times[0], data["computed"])
        self.assertLessEqual(times[-1], data["computed"] + source.AHEAD_S)
        self.assertEqual(len(times), 8, "two days of dawn, rise, set and dusk")

    def test_the_two_days_before_are_listed_for_a_clock_that_is_set_back(self) -> None:
        data = self.at(utc(2026, 11, 25, 11))
        times = [event["at"] for event in data["earlier"]]
        self.assertEqual(times, sorted(times))
        self.assertGreater(times[0], data["computed"] - source.BEHIND_S)
        self.assertLessEqual(times[-1], data["computed"])
        self.assertEqual([event["kind"] for event in data["earlier"]][-2:], ["dawn", "rise"])
        self.assertEqual(len(times), 8)
        # What held at each of those moments is what the run of then said itself.
        for event in data["earlier"]:
            state = self.at(event["at"] + 1)["state"]
            self.assertEqual(state, source.STATE_AFTER[event["kind"]], event)


class NearThePoles(EarthCase):
    """Where the sun does not cross the horizon, or not the height of twilight."""

    def test_midnight_sun(self) -> None:
        data = self.at(utc(2026, 6, 24, 23), LONGYEARBYEN)
        self.assertEqual((data["state"], data["events"]), ("day", []))

    def test_first_day_of_the_midnight_sun_is_day(self) -> None:
        # The sun sets late on 18 April and rises again shortly after midnight. That rise is
        # not among the crossings, which are looked for around noon.
        evening = self.at(utc(2026, 4, 18, 23), LONGYEARBYEN)
        self.assertEqual(evening["state"], "twilight")
        for hour in (3, 12, 21):
            with self.subTest(hour=hour):
                self.assertEqual(self.at(utc(2026, 4, 19, hour), LONGYEARBYEN)["state"], "day")

    def test_polar_night(self) -> None:
        data = self.at(utc(2026, 12, 21, 11), LONGYEARBYEN)
        self.assertEqual((data["state"], data["events"]), ("night", []))

    def test_polar_night_with_twilight_at_noon(self) -> None:
        # In Tromsø the sun stays below the horizon in early January but comes within 6 degrees.
        noon = self.at(utc(2026, 1, 5, 10), TROMSO)
        self.assertEqual(noon["state"], "twilight")
        self.assertEqual(set(self.kinds(noon)), {"dawn", "dusk"})
        self.assertEqual(self.at(utc(2026, 1, 5, 20), TROMSO)["state"], "night")

    def test_bright_night_stays_twilight_from_sunset_to_sunrise(self) -> None:
        # At 62 degrees north at midsummer the sun sets but does not sink 6 degrees.
        data = self.at(utc(2026, 6, 21, 21), SUNDSVALL)
        self.assertEqual(data["state"], "twilight")
        self.assertEqual(self.kinds(data)[:2], ["rise", "set"])

    def test_short_night_of_stockholm(self) -> None:
        data = self.at(utc(2026, 6, 21, 22, 30), STOCKHOLM)
        self.assertEqual(data["state"], "night")
        self.assertEqual(self.kinds(data)[:2], ["dawn", "rise"])


class Contract(EarthCase):
    """Shape of the result, the place, and the next run."""

    def test_without_a_place_only_the_sun(self) -> None:
        unusable = ({"lat": "52", "lon": 13}, {"lat": 91, "lon": 0}, {"lat": True, "lon": 1})
        for place in (None, {}, *unusable):
            data = self.at(utc(2026, 11, 25, 11), place)
            self.assertEqual((data["place"], data["state"], data["events"]), (None, None, []))
            self.assertEqual(data["earlier"], [])
            self.assertAlmostEqual(data["sun"]["lat"], -20.8, delta=0.05)

    def test_missing_context_is_no_error(self) -> None:
        result = source.fetch({**self.request(), "context": {}})
        self.assertIsNone(result["data"]["place"])

    def test_next_run_within_the_hour(self) -> None:
        self.assertEqual(self.fetch()["next_s"], HOUR_S)

    def test_example_data_has_the_shape_of_the_result(self) -> None:
        data = self.at(EXAMPLE_MOMENT)
        example = json.loads((PLUGIN / "tests/data/example.json").read_text(encoding="utf-8"))
        self.assertEqual(data, example)

    def test_runs_in_the_starter_without_a_network(self) -> None:
        request = {"settings": {"turn": False}, "context": {"place": BERLIN}}
        outcome = run_in_starter(PLUGIN, request)
        self.assertEqual(outcome.error, "")
        self.assertIsNotNone(outcome.result)
        data = (outcome.result or {})["data"]
        self.assertEqual(set(data), {"computed", "sun", "place", "state", "events", "earlier"})
        self.assertEqual(outcome.denied, [])
