"""Retries after failures, through the whole service: only what failed, in growing pauses.

The service runs with ALUDRA_RETRY_BASE=2 (instead of 20 s). Three sources fail from the
start. Expected: only these are asked again (after 2, 4, 8, 16 s ...). After the repair
exactly one successful fetch each and then quiet. The rules themselves are tested without
a network in test_plugin_worker.py and in the tests of the plugins.
"""

from __future__ import annotations

import collections
import time
from typing import Any, ClassVar

from service.tests.api_support import ApiCase
from tests.lib.waiting import wait_until

BROKEN = ["/ts/news?ressort=sport", "/luft", "/rss/bbc"]
PLACE = {"name": "München", "lat": 48.14, "lon": 11.58}
PAUSES_S = (2, 4, 8, 16)
# A pause counts from the start of the failed attempt (Pace.failed). The mock sees the request
# later, after the runner process has started and the requests before it in the same fetch.
# That delay differs from attempt to attempt, most at the first one, where every plugin starts
# at once: measured up to 0.4 s apart alone and 1.3 s apart with six runs side by side. A gap
# between two requests is therefore its pause give or take the difference of two delays.
REQUEST_LATENESS_S = 1.5


class RetryTest(ApiCase):
    """One scenario in four steps. The steps build on each other."""

    environment: ClassVar[dict[str, str]] = {
        "ALUDRA_RETRY_BASE": "2",
    }
    broken: ClassVar[list[str]] = BROKEN
    wait_for_sources: ClassVar[bool] = False

    def times(self) -> dict[str, list[float]]:
        """Return the request times per source."""
        times: dict[str, list[float]] = collections.defaultdict(list)
        for seconds, path in self.stack.mock.requests():
            times[path.split("?latitude")[0]].append(seconds)
        return times

    def counts(self) -> dict[str, int]:
        return {path: len(times) for path, times in self.times().items()}

    def news(self, category: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = self.plugin("news")["data"]["categories"][category]
        return items

    def arabic(self) -> list[str]:
        """Return the sources of the Arabic headlines (BBC and France 24 share the category)."""
        return [item["source"] for item in self.news("headlines") if item["language"] == "ar"]

    def test_retries_and_repair(self) -> None:
        self.growing_pauses()
        self.what_works_is_shown()
        self.repair()
        self.new_place_fetches_the_weather_only()

    def growing_pauses(self) -> None:
        wait_until(lambda: all(self.counts().get(path, 0) >= 5 for path in BROKEN), timeout=45)
        times = self.times()
        for path in BROKEN:
            gaps = [later - earlier for earlier, later in zip(times[path], times[path][1:])]
            message = f"{path}: {[round(gap, 2) for gap in gaps]}"
            self.assertGreaterEqual(len(gaps), len(PAUSES_S), message)
            for gap, pause in zip(gaps, PAUSES_S):
                self.assertAlmostEqual(gap, pause, delta=REQUEST_LATENESS_S, msg=message)
            self.assertLessEqual(len(times[path]), 6, path)
        others = {path: count for path, count in self.counts().items() if path not in BROKEN}
        self.assertGreaterEqual(len(others), 12, others)
        self.assertEqual(set(others.values()), {1}, others)

    def what_works_is_shown(self) -> None:
        weather = self.plugin("weather")["data"]
        self.assertIn("current", weather)
        self.assertIsNone(weather["air"])
        self.assertEqual(self.news("sports"), [])
        self.assertEqual(set(self.arabic()), {"France 24"})
        german = [item for item in self.news("headlines") if item["language"] == "de"]
        self.assertEqual(len(german), 8)

    def repair(self) -> None:
        self.stack.mock.broken = []
        before = self.counts()
        wait_until(lambda: all(self.counts()[path] > before[path] for path in BROKEN), timeout=45)
        middle = self.counts()
        time.sleep(8)  # nothing may follow: the next regular fetch is minutes away
        after = self.counts()
        for path in BROKEN:
            self.assertEqual((middle[path], after[path]), (before[path] + 1, middle[path]), path)
        again = {path: count for path, count in after.items() if path not in BROKEN and count != 1}
        self.assertEqual(again, {})
        self.assertEqual(len(self.news("sports")), 10)
        self.assertEqual(self.plugin("weather")["data"]["air"]["european_aqi"], 21)
        self.assertEqual(self.arabic()[:2], ["BBC Arabic", "France 24"])

    def new_place_fetches_the_weather_only(self) -> None:
        before = self.counts()
        self.assertEqual(self.post("/api/v2/settings", {"place": PLACE})[0], 200)
        wait_until(
            lambda: all(self.counts()[path] > before[path] for path in ("/wetter", "/luft")),
            timeout=10,
        )
        time.sleep(1)  # anything fetched by mistake would have arrived by now
        change = {path: count - before.get(path, 0) for path, count in self.counts().items()}
        expected = {path: int(path in ("/wetter", "/luft")) for path in change}
        self.assertEqual(change, expected)
