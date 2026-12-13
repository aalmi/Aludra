"""The data part of `weather`: how long a part whose source fails stays visible."""

from __future__ import annotations

import unittest

from frame_kit import net

from plugins.weather import source
from plugins.weather.tests.test_source import NOW, SourceTest, recorded


class GreatestAge(SourceTest):
    """Kept values are shown up to `MAX_AGE_S`. After that the weather says it has none."""

    def test_forecast_is_shown_only_up_to_its_greatest_age(self) -> None:
        previous = self.fetch()["data"]
        self.fake.forecast = net.FetchError("broken", status=500)
        self.now = NOW + source.MAX_AGE_S - 1
        kept = self.fetch(previous)["data"]
        self.assertEqual(kept["current"], previous["current"], "just below: still shown")
        self.assertIsNone(kept["error"])
        self.now = NOW + source.MAX_AGE_S
        result = self.fetch(kept)
        self.assertIs(result["incomplete"], True)
        # The failed forecast does not shorten the wait: the service repeats with growing pauses.
        self.assertGreater(result["next_s"], source.MIN_NEXT_S)
        expired = result["data"]
        self.assertEqual(set(source.EXPIRED_FORECAST), set(source.FORECAST_KEYS))
        for key, value in source.EXPIRED_FORECAST.items():
            self.assertEqual(expired[key], value, key)
        self.assertEqual(expired["error"], source.UNAVAILABLE)
        self.assertEqual(expired["fetched"]["forecast"], None)
        self.assertEqual(expired["air"], previous["air"], "the air quality was fetched since")
        self.now += 60
        again = self.fetch(expired)  # no forecast left, but the run goes on (the air quality)
        self.assertEqual((again["data"]["error"], again["incomplete"]), (source.UNAVAILABLE, True))
        self.fake.forecast = recorded("forecast.json")
        back = self.fetch(expired)["data"]
        self.assertEqual((back["current"]["code"], back["error"]), (3, None))

    def test_air_quality_goes_by_its_own_age_after_the_forecast_was_dropped(self) -> None:
        previous = self.fetch()["data"]
        self.fake.forecast = net.FetchError("broken", status=500)
        self.now = NOW + source.MAX_AGE_S
        expired = self.fetch(previous)["data"]
        self.assertEqual(expired["fetched"], {"forecast": None, "air": self.now})
        self.fake.air = net.FetchError("broken", status=500)
        self.now += source.MAX_AGE_S - 1
        kept = self.fetch(expired)["data"]
        self.assertEqual(kept["air"], expired["air"], "the air quality of the last fetch stays")
        self.now += 1
        dropped = self.fetch(kept)["data"]
        self.assertEqual((dropped["air"], dropped["fetched"]["air"]), (None, None))
        self.assertEqual(dropped["error"], source.UNAVAILABLE)

    def test_first_run_without_a_forecast_fails(self) -> None:
        self.fake.forecast = net.FetchError("no network", offline=True)
        with self.assertRaises(net.FetchError):  # nothing to show: the service says so
            self.fetch(None)

    def test_forecast_from_the_future_is_not_kept(self) -> None:
        previous = self.fetch()["data"]
        self.now = NOW - 3600  # the clock was set back
        self.fake.forecast = net.FetchError("broken", status=500)
        self.assertEqual(self.fetch(previous)["data"]["error"], source.UNAVAILABLE)

    def test_air_is_shown_only_up_to_its_greatest_age(self) -> None:
        previous = self.fetch()["data"]
        self.now = NOW + source.MAX_AGE_S
        self.fake.air = net.FetchError("no network", offline=True)
        result = self.fetch(previous)
        self.assertIsNone(result["data"]["air"])
        self.assertEqual(result["data"]["fetched"], {"forecast": self.now, "air": None})
        self.assertIsNone(result["data"]["error"], "the forecast is fresh")


if __name__ == "__main__":
    unittest.main()
