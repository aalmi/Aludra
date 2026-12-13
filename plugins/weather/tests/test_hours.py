"""The hours of the forecast as Unix time, also across the night the clocks change."""

from __future__ import annotations

import calendar
import copy
import unittest
from typing import Any

from plugins.weather import open_meteo
from plugins.weather.tests.test_source import recorded

# 29 March 2026 in Berlin: after 1:59 winter time comes 3:00 summer time.
SPRING = ["2026-03-29T00:00", "2026-03-29T01:00", "2026-03-29T03:00", "2026-03-29T04:00"]
ONE_O_CLOCK = calendar.timegm((2026, 3, 29, 0, 0, 0))  # 1:00 winter time is 0:00 UTC
# 25 October 2026 in Berlin: after 2:59 summer time comes 2:00 winter time, the hour 2 twice.
AUTUMN = ["2026-10-25T01:00", "2026-10-25T02:00", "2026-10-25T02:00", "2026-10-25T03:00"]
ONE_O_CLOCK_AUTUMN = calendar.timegm((2026, 10, 24, 23, 0, 0))  # 1:00 summer time


def forecast(times: list[str], **document: Any) -> dict[str, Any]:
    """Return the recorded forecast with these hours (local times of the place)."""
    answer: dict[str, Any] = copy.deepcopy(recorded("forecast.json"))
    hourly = answer["hourly"]
    for key in hourly:
        hourly[key] = (hourly[key] * len(times))[: len(times)]
    hourly["time"] = times
    answer.update(document)
    return answer


def unix_times(answer: dict[str, Any]) -> list[int]:
    """Return the Unix times of the hours the plugin reads from an answer."""
    return [hour["time"] for hour in open_meteo.read_forecast(answer)["hours"]]


class Hours(unittest.TestCase):
    """The zone of the place decides. Its offset only when the zone is unknown."""

    def test_the_hour_the_clocks_go_forward(self) -> None:
        found = unix_times(forecast(SPRING))  # the recorded answer names Europe/Berlin
        self.assertEqual(found, [ONE_O_CLOCK - 3600 + 3600 * step for step in range(4)])

    def test_the_hour_the_clocks_go_back_comes_twice(self) -> None:
        found = unix_times(forecast(AUTUMN))
        self.assertEqual(found, [ONE_O_CLOCK_AUTUMN + 3600 * step for step in range(4)])

    def test_unknown_zone_falls_back_to_the_offset(self) -> None:
        for zone in ("Mars/Olympus_Mons", "GMT", 5, None):
            with self.subTest(zone=zone):
                found = unix_times(forecast(SPRING[:2], timezone=zone, utc_offset_seconds=3600))
                self.assertEqual(found, [ONE_O_CLOCK - 3600, ONE_O_CLOCK])


if __name__ == "__main__":
    unittest.main()
