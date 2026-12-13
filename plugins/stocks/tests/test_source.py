"""The stocks plugin as the service sees it: shape, setup, due parts, failing sources."""

from __future__ import annotations

import json
import math
import os
import time
from typing import Any
from unittest import mock

from plugins.stocks import source
from plugins.stocks.tests import support
from plugins.stocks.tests.support import FINNHUB, KEY, RATE, SHARES
from tests.lib import plugin_testing

NUMBER = (int, float)
QUOTE_TYPES: dict[str, tuple[type, ...]] = {
    "symbol": (str,),
    "name": (str,),
    "price_usd": NUMBER,
    "change_usd": NUMBER,
    "change_percent": NUMBER,
    "high_usd": (*NUMBER, type(None)),
    "low_usd": (*NUMBER, type(None)),
    "previous_close_usd": (*NUMBER, type(None)),
    "fetched": (int,),
}
NO_PRICE = support.invented("quote-unknown.json")
OFFLINE = plugin_testing.offline()


class ShapeTest(support.StocksCase):
    """`data` has exactly the fields and types of the README."""

    def test_complete_shape(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data", "next_s"})
        data = result["data"]
        self.assertEqual(set(data), {"quotes", "usd_to_eur", "fetched", "error"})
        self.assertEqual(data["fetched"], {"quotes": self.now, "rate": self.now})
        self.assertIsNone(data["error"])
        self.assertEqual(data["usd_to_eur"], 0.9)
        self.assertIsInstance(data["usd_to_eur"], float)
        self.assertEqual(len(data["quotes"]), 3)
        for quote in data["quotes"]:
            self.assertEqual(set(quote), set(QUOTE_TYPES))
            for key, types in QUOTE_TYPES.items():
                self.assertIsInstance(quote[key], types, key)
                self.assertNotIsInstance(quote[key], bool, key)

    def test_values_of_a_quote(self) -> None:
        self.assertEqual(
            self.fetch()["data"]["quotes"][0],
            {
                "symbol": "BSPA",
                "name": "Beispiel Ag",
                "price_usd": 191.57,
                "change_usd": -1.21,
                "change_percent": -0.6277,
                "high_usd": 193.36,
                "low_usd": 190.4,
                "previous_close_usd": 192.78,
                "fetched": self.now,
            },
        )

    def test_quotes_follow_the_order_and_names_of_the_settings(self) -> None:
        quotes = self.fetch(symbols=SHARES[::-1])["data"]["quotes"]
        self.assertEqual([quote["symbol"] for quote in quotes], ["PRB1", "MUSA", "BSPA"])
        self.assertEqual([quote["name"] for quote in quotes], ["", "Muster Holding", "Beispiel Ag"])

    def test_addresses_of_the_sources(self) -> None:
        self.fetch(symbols=[{"value": "BRK-B", "label": "x"}, {"value": "A B", "label": "y"}])
        expected = [
            RATE,
            f"{FINNHUB}/quote?symbol=BRK-B",
            f"{FINNHUB}/quote?symbol=A%20B",
        ]
        self.assertEqual(self.net.requests, expected)
        self.assertEqual(self.net.keys[1:], [KEY, KEY], "the key goes in a header")

    def test_addresses_can_be_redirected(self) -> None:
        local = {
            "ALUDRA_FINNHUB": "http://127.0.0.1:1/finnhub",
            "ALUDRA_EXCHANGE_RATE": "http://127.0.0.1:1/kurs",
        }
        with mock.patch.dict(os.environ, local):
            self.fetch(symbols=SHARES[:1])
        expected = [
            "http://127.0.0.1:1/kurs",
            "http://127.0.0.1:1/finnhub/quote?symbol=BSPA",
        ]
        self.assertEqual(self.net.requests, expected)

    def test_share_without_price_is_left_out(self) -> None:
        for answer in (
            NO_PRICE,
            b'{"c": null}',
            b"{}",
            b'{"c": "191.57"}',
            b'{"c": -3}',
            b'{"c": true}',
        ):
            with self.subTest(answer=answer):
                self.net.quotes["MUSA"] = answer
                data = self.fetch()["data"]
                self.assertEqual([quote["symbol"] for quote in data["quotes"]], ["BSPA", "PRB1"])
                self.assertIsNone(data["error"])
                self.assertEqual(data["fetched"]["quotes"], self.now)

    def test_no_share_has_a_price(self) -> None:
        self.net.quote = NO_PRICE
        result = self.fetch()
        self.assertEqual(result["data"]["quotes"], [])
        self.assertEqual(result["data"]["error"], "no_quotes", "not to be taken for loading")
        self.assertEqual(result["data"]["fetched"]["quotes"], self.now)
        self.assertNotIn("incomplete", result)
        self.net.quote = support.invented("quote.json")
        later = self.fetch(self.later(result["data"], 300))["data"]
        self.assertIsNone(later["error"])

    def test_missing_or_odd_fields_of_a_quote(self) -> None:
        self.net.quote = (
            b'{"c": 12, "h": 0, "l": "x", "d": null, "dp": [1], "pc": 1e999, "t": 1e999}'
        )
        quote = self.fetch()["data"]["quotes"][0]
        self.assertEqual(
            quote,
            {
                "symbol": "BSPA",
                "name": "Beispiel Ag",
                "price_usd": 12.0,
                "change_usd": 0.0,
                "change_percent": 0.0,
                "high_usd": None,
                "low_usd": None,
                "previous_close_usd": None,
                "fetched": self.now,
            },
        )
        self.net.quote = b'{"c": 1' + b"0" * 400 + b"}"
        self.assertEqual(self.fetch()["data"]["quotes"], [])


class SetupTest(support.StocksCase):
    """Without key or without shares the plugin says what is missing and asks nobody."""

    def test_no_key(self) -> None:
        result = self.fetch(key="")
        self.assertEqual(result, {"setup": "key"})
        self.assertEqual(self.fetch(key="", symbols=[]), result)
        self.assertEqual(self.net.requests, [])

    def test_no_symbol(self) -> None:
        self.assertEqual(self.fetch(symbols=[]), {"setup": "symbols"})
        self.assertEqual(self.net.requests, [])


class DueTest(support.StocksCase):
    """Quotes are fetched every five minutes, the rate every six hours."""

    def test_fresh_parts_are_not_fetched_again(self) -> None:
        first = self.fetch()
        self.assertEqual(first["next_s"], 300)
        second = self.fetch(self.later(first["data"], 239))
        self.assertEqual(self.net.requests, [])
        self.assertEqual(second["data"], first["data"])
        self.assertEqual(second["next_s"], 61)

    def test_quotes_are_due_one_minute_before_their_interval(self) -> None:
        first = self.fetch()["data"]
        second = self.fetch(self.later(first, 240))
        self.assertEqual(self.net.quote_requests(), ["BSPA", "MUSA", "PRB1"])
        self.assertEqual(len(self.net.requests), 3)
        self.assertEqual(
            second["data"]["fetched"], {"quotes": self.now, "rate": first["fetched"]["rate"]}
        )
        self.assertEqual(second["next_s"], 300)

    def test_rate_is_due_after_six_hours(self) -> None:
        data = self.fetch()["data"]
        self.net.rate = support.rate_answer(0.8)
        data = self.fetch(self.later(data, 6 * 3600 - 61))["data"]
        self.assertNotIn(RATE, self.net.requests)
        self.assertEqual(data["usd_to_eur"], 0.9)
        data = self.fetch(self.later(data, 1))["data"]
        self.assertIn(RATE, self.net.requests)
        self.assertEqual((data["usd_to_eur"], data["fetched"]["rate"]), (0.8, self.now))

    def test_changed_settings_fetch_the_quotes_at_once_but_not_the_rate(self) -> None:
        first = self.fetch()["data"]
        second = self.fetch(self.later(first, 10), changed=True, symbols=SHARES[1:])
        self.assertEqual(self.net.quote_requests(), ["MUSA", "PRB1"])
        self.assertEqual(len(self.net.requests), 2)
        self.assertEqual([quote["symbol"] for quote in second["data"]["quotes"]], ["MUSA", "PRB1"])

    def test_time_from_the_future_counts_as_due(self) -> None:
        data = self.fetch()["data"]
        self.fetch(self.later(data, -5000))
        self.assertEqual(len(self.net.requests), 4)

    def test_previous_data_of_an_unknown_shape_is_ignored(self) -> None:
        odd: tuple[Any, ...] = (
            "x",
            [],
            {"quotes": 3, "fetched": 4},
            {"quotes": [1], "fetched": {}},
        )
        for previous in odd:
            with self.subTest(previous=previous):
                result = self.fetch(previous)
                self.assertEqual(len(self.net.requests), 4)
                self.assertEqual(len(result["data"]["quotes"]), 3)


class QuoteFailureTest(support.StocksCase):
    """A failed quote request names its reason and keeps the last prices."""

    def assert_error(self, answer: Any, error: str, incomplete: bool) -> None:
        self.net.quote = answer
        result = self.fetch()
        self.assertEqual(result["data"]["quotes"], [])
        self.assertEqual(result["data"]["error"], error)
        self.assertIsNone(result["data"]["fetched"]["quotes"])
        self.assertEqual(result.get("incomplete", False), incomplete)
        self.assertEqual(self.net.quote_requests(), ["BSPA"])
        # A refused key is refused until the user enters another one (fetched at once).
        self.assertEqual(result["next_s"], 3600 if error == "key_rejected" else 300)

    def test_reason_by_http_status(self) -> None:
        self.assert_error(401, "key_rejected", incomplete=False)
        self.assert_error(403, "key_rejected", incomplete=False)
        self.assert_error(429, "rate_limited", incomplete=False)
        self.assert_error(500, "unavailable", incomplete=False)
        self.assert_error(404, "unavailable", incomplete=False)

    def test_a_refused_key_waits_its_hour_also_without_a_rate(self) -> None:
        self.net.quote = 401
        self.net.rate = OFFLINE
        result = self.fetch()
        self.assertEqual(result["data"]["error"], "key_rejected")
        self.assertNotIn("incomplete", result, "no tries before the hour is up")
        self.assertEqual(result["next_s"], 3600)

    def test_wrong_key(self) -> None:
        result = self.fetch(key="another")
        self.assertEqual(result["data"]["error"], "key_rejected")
        self.assertNotIn("another", json.dumps(result))

    def test_no_network_is_repeated_soon(self) -> None:
        self.assert_error(OFFLINE, "unavailable", incomplete=True)
        self.assert_error(TimeoutError(), "unavailable", incomplete=True)

    def test_unreadable_answers(self) -> None:
        for answer in (b"<html>Wartung</html>", b"[1]", b'"x"', b"", b"\xff"):
            with self.subTest(answer=answer):
                self.assert_error(answer, "unavailable", incomplete=False)

    def test_failure_keeps_the_previous_quotes_and_their_time(self) -> None:
        first = self.fetch()["data"]
        self.net.quote = 429
        second = self.fetch(self.later(first, 300))
        self.assertEqual(second["data"]["quotes"], first["quotes"])
        self.assertEqual(second["data"]["fetched"], first["fetched"])
        self.assertEqual(second["data"]["error"], "rate_limited")
        self.assertEqual(second["next_s"], 300)
        self.net.quote = support.invented("quote.json")
        third = self.fetch(self.later(second["data"], 300))
        self.assertIsNone(third["data"]["error"])
        self.assertEqual(third["data"]["fetched"]["quotes"], self.now)

    def test_failure_keeps_only_quotes_of_shares_still_chosen(self) -> None:
        first = self.fetch()["data"]
        self.net.quote = OFFLINE
        chosen = [SHARES[2], {"value": "NEUX", "label": "Neu"}, SHARES[0]]
        second = self.fetch(self.later(first, 10), changed=True, symbols=chosen)
        self.assertEqual([quote["symbol"] for quote in second["data"]["quotes"]], ["PRB1", "BSPA"])
        self.assertTrue(second["incomplete"])

    def test_failure_after_the_first_share_keeps_what_this_run_fetched(self) -> None:
        self.net.quotes["MUSA"] = 429
        result = self.fetch()
        self.assertEqual(self.net.quote_requests(), ["BSPA", "MUSA"])
        self.assertEqual([quote["symbol"] for quote in result["data"]["quotes"]], ["BSPA"])
        self.assertEqual(result["data"]["fetched"]["quotes"], self.now)
        self.assertEqual(result["data"]["error"], "rate_limited")
        self.assertNotIn("incomplete", result)

    def test_failure_after_the_first_share_keeps_the_last_prices_of_the_others(self) -> None:
        first = self.fetch()["data"]
        self.net.quote = support.invented("quote.json").replace(b'"c":', b'"c": 1, "x":')
        self.net.quotes["MUSA"] = 429
        second = self.fetch(self.later(first, 300))["data"]
        self.assertEqual([quote["symbol"] for quote in second["quotes"]], ["BSPA", "MUSA", "PRB1"])
        self.assertEqual(second["quotes"][0]["price_usd"], 1, "new price of the first share")
        self.assertEqual(second["quotes"][1:], first["quotes"][1:])
        self.assertEqual(second["fetched"]["quotes"], first["fetched"]["quotes"])
        self.assertEqual(second["error"], "rate_limited")

    def test_slow_source_ends_the_run_in_time_with_the_last_prices(self) -> None:
        first = self.fetch()["data"]
        clock = [0.0]
        timeouts: list[float] = []

        def slow(url: str, limit_bytes: int, timeout_s: float, *options: Any) -> bytes:
            timeouts.append(timeout_s)
            clock[0] += timeout_s  # every request takes as long as it may
            return self.net.download(url, limit_bytes, timeout_s, *options)

        plugin_testing.replace_network(self, slow)
        with mock.patch.object(time, "monotonic", lambda: clock[0]):
            second = self.fetch(self.later(first, 300))["data"]
        self.assertLessEqual(clock[0], source.BUDGET_S)
        self.assertEqual(len(timeouts), 2, "the third share is not asked for any more")
        fresh = [{**quote, "fetched": self.now} for quote in first["quotes"][:2]]
        self.assertEqual(second["quotes"], fresh + first["quotes"][2:])
        self.assertEqual(second["fetched"]["quotes"], first["fetched"]["quotes"])
        self.assertEqual(second["error"], "unavailable")

    def test_error_stays_until_the_next_request(self) -> None:
        self.net.quotes["MUSA"] = 429
        first = self.fetch()["data"]
        second = self.fetch(self.later(first, 100))
        self.assertEqual(self.net.requests, [])
        self.assertEqual(second["data"]["error"], "rate_limited")


class RateTest(support.StocksCase):
    """The rate must be believable. Without any rate a euro display is incomplete."""

    def test_answers_that_are_no_rate(self) -> None:
        odd: tuple[Any, ...] = tuple(
            support.rate_answer(rate) for rate in (0.3, 3, 80, "0.9", True, math.nan, None, [0.9])
        )
        # Another pair of currencies, and the shape of the version before (`rates`).
        odd += (support.rate_answer(0.9, base="EUR"), support.rate_answer(0.9, quote="GBP"))
        odd += (b'{"base": "USD", "rates": {"EUR": 0.9}}', b"{}", b"[]", b"<html>", 500, OFFLINE)
        for answer in odd:
            with self.subTest(answer=answer):
                self.net.rate = answer
                result = self.fetch()
                self.assertIsNone(result["data"]["usd_to_eur"])
                self.assertIsNone(result["data"]["fetched"]["rate"])
                self.assertEqual(len(result["data"]["quotes"]), 3)
                self.assertTrue(result["incomplete"])
                self.assertNotIn("incomplete", self.fetch(currency="usd"))

    def test_bounds_of_a_believable_rate(self) -> None:
        for rate in (0.31, 1, 2.99):
            self.net.rate = support.rate_answer(rate)
            self.assertEqual(self.fetch()["data"]["usd_to_eur"], rate)

    def test_failed_rate_keeps_the_previous_one(self) -> None:
        first = self.fetch()["data"]
        self.net.rate = OFFLINE
        second = self.fetch(self.later(first, 7 * 3600))
        self.assertEqual(second["data"]["usd_to_eur"], 0.9)
        self.assertEqual(second["data"]["fetched"]["rate"], first["fetched"]["rate"])
        self.assertNotIn("incomplete", second)
        self.net.rate = support.invented("rate.json")
        third = self.fetch(self.later(second["data"], 300))
        self.assertEqual(third["data"]["fetched"]["rate"], self.now)

    def test_a_rate_that_cannot_be_renewed_for_days_is_given_up(self) -> None:
        first = self.fetch()["data"]
        self.net.rate = OFFLINE
        kept = self.fetch(self.later(first, source.RATE_MAX_AGE_S - 60))
        self.assertEqual(kept["data"]["usd_to_eur"], 0.9)
        old = self.fetch(self.later(kept["data"], 120))
        self.assertEqual((old["data"]["usd_to_eur"], old["data"]["fetched"]["rate"]), (None, None))
        self.assertTrue(old.get("incomplete"), "a euro display has no rate: ask again soon")
        ahead = self.fetch(self.later(first, -3 * source.RATE_MAX_AGE_S))  # the clock set back
        self.assertIsNone(ahead["data"]["usd_to_eur"])

    def test_missing_rate_is_asked_again_in_the_next_run(self) -> None:
        self.net.rate = OFFLINE
        first = self.fetch()
        self.net.rate = support.invented("rate.json")
        second = self.fetch(self.later(first["data"], 20))
        self.assertEqual(self.net.requests, [RATE])
        self.assertEqual(second["data"]["usd_to_eur"], 0.9)
        self.assertNotIn("incomplete", second)
