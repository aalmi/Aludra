"""The stocks plugin keeps each price for two hours after it was fetched, and no longer."""

from __future__ import annotations

from plugins.stocks import source
from plugins.stocks.tests import support


class KeptPricesTest(support.StocksCase):
    """While requests fail, each price stays as long as it may by its own time."""

    def test_failure_drops_prices_two_hours_old(self) -> None:
        first = self.fetch()["data"]
        self.net.quote = 500
        kept = self.fetch(self.later(first, source.MAX_AGE_S - 1))["data"]
        self.assertEqual(kept["quotes"], first["quotes"])
        dropped = self.fetch(self.later(kept, 1))["data"]
        self.assertEqual((dropped["quotes"], dropped["fetched"]["quotes"]), ([], None))
        self.assertEqual(dropped["error"], "unavailable")

    def test_old_prices_of_the_others_go_while_new_ones_stay(self) -> None:
        first = self.fetch()["data"]
        self.net.quotes["MUSA"] = 429
        second = self.fetch(self.later(first, source.MAX_AGE_S))["data"]
        self.assertEqual([quote["symbol"] for quote in second["quotes"]], ["BSPA"])
        self.assertEqual(second["fetched"]["quotes"], self.now)

    def test_a_fresh_price_stays_while_older_ones_go(self) -> None:
        first = self.fetch()["data"]
        self.net.quotes["MUSA"] = 429
        second = self.fetch(self.later(first, source.MAX_AGE_S - 1200))["data"]
        self.assertEqual(second["quotes"][0]["fetched"], self.now)
        self.assertEqual(second["fetched"]["quotes"], first["fetched"]["quotes"], "the oldest")
        self.net.quote = 500
        third = self.fetch(self.later(second, 1500))["data"]
        self.assertEqual([quote["symbol"] for quote in third["quotes"]], ["BSPA"])
        self.assertEqual(third["fetched"]["quotes"], second["quotes"][0]["fetched"])

    def test_prices_of_an_earlier_version_count_by_the_time_of_all(self) -> None:
        first = self.fetch()["data"]
        for quote in first["quotes"]:
            del quote["fetched"]
        self.net.quote = 500
        kept = self.fetch(self.later(first, source.MAX_AGE_S - 1))["data"]
        self.assertEqual([quote["fetched"] for quote in kept["quotes"]], [self.now - 7199] * 3)
        self.assertEqual(self.fetch(self.later(first, 1))["data"]["quotes"], [])

    def test_prices_from_the_future_count_as_old(self) -> None:
        first = self.fetch()["data"]
        self.net.quote = 500
        self.now -= source.MAX_AGE_S
        self.assertEqual(self.fetch(first)["data"]["quotes"], [])
