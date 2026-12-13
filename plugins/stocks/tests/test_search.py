"""The search for shares, and the rule that the access key appears nowhere."""

from __future__ import annotations

import json
import traceback
import urllib.error
from typing import Any

from frame_kit import net

from plugins.stocks import source
from plugins.stocks.tests import support
from plugins.stocks.tests.support import FINNHUB, KEY

LONG_NAME = "Erfundene Gesellschaft Mit Einem Sehr Langen Namen Fuer Die Grenze Von Sechzig"


class SearchTest(support.StocksCase):
    """`search` offers what Finnhub has quotes for and says what is missing."""

    def search(self, query: str, key: str = "symbols", access_key: str = KEY) -> dict[str, Any]:
        settings = {"key": access_key, "symbols": [], "currency": "eur"}
        request = {"key": key, "query": query, "settings": settings, "context": {}}
        return source.search({**request, "files_dir": "/nonexistent"})

    def test_results(self) -> None:
        results = self.search("beispiel")["results"]
        self.assertEqual(
            [result["value"] for result in results],
            ["BSPA", "BSPH", "MUSA", "MUWF", "ERFG", "PRB1", "PRB2", "PRB3"],
        )
        self.assertEqual(results[0], {"value": "BSPA", "label": "Beispiel Ag"})
        self.assertEqual(results[2]["label"], "Muster Holding Sa-Spon Adr")
        self.assertEqual(results[4]["label"], LONG_NAME[:60])
        self.assertEqual(len(results[4]["label"]), 60)

    def test_a_class_of_shares_can_be_chosen_a_foreign_listing_cannot(self) -> None:
        entries = [
            {"symbol": symbol, "type": "Common Stock", "description": "MUSTER INC"}
            for symbol in ("MUS.B", "MUS.A", "MUS.DE", "MUS.TO", "MU.S.B", "MUS.PR")
        ]
        self.net.search = json.dumps({"result": entries}).encode()
        found = [result["value"] for result in self.search("muster")["results"]]
        self.assertEqual(found, ["MUS.B", "MUS.A"])

    def test_names_are_written_as_they_are_read(self) -> None:
        names = {
            "MUSTER HOLDING SA-SPON ADR": "Muster Holding Sa-Spon Adr",
            "M&M BEISPIEL INC": "M&M Beispiel Inc",
            "MUSTERMANN'S CORP": "Mustermann's Corp",
            "O'MUSTER  AUTOMOTIVE": "O'Muster Automotive",
            "3M-BEISPIEL CO": "3M-Beispiel Co",
            "ÖSTLICHE WERKE AG": "Östliche Werke Ag",
        }
        entries = [
            {"symbol": f"MU{number}", "type": "ADR", "description": name}
            for number, name in enumerate(names)
        ]
        self.net.search = json.dumps({"result": entries}).encode()
        found = [result["label"] for result in self.search("muster")["results"]]
        self.assertEqual(found, list(names.values()))

    def test_address_of_the_search(self) -> None:
        self.search("  beispiel & söhne ")
        query = "beispiel%20%26%20s%C3%B6hne"
        self.assertEqual(self.net.requests, [f"{FINNHUB}/search?exchange=US&q={query}"])
        self.assertEqual(self.net.keys, [KEY], "the key goes in a header, not in the address")
        self.search("x" * 100)
        self.assertTrue(self.net.requests[-1].endswith("q=" + "x" * 40), "cut to 40")

    def test_short_query_asks_nobody(self) -> None:
        for query in ("", "a", "  a  "):
            self.assertEqual(self.search(query), {"results": []})
        self.assertEqual(self.net.requests, [])

    def test_no_key(self) -> None:
        expected = {"setup": "key"}
        self.assertEqual(self.search("beispiel", access_key=""), expected)
        self.assertEqual(self.net.requests, [])

    def test_key_refused_by_the_source(self) -> None:
        expected = {"setup": "key_rejected"}
        self.assertEqual(self.search("beispiel", access_key="another"), expected)
        self.net.search = 403
        self.assertEqual(self.search("beispiel"), expected)

    def test_other_failures_raise(self) -> None:
        failures: tuple[Any, ...] = (429, 500, urllib.error.URLError("no network"), b"<html>")
        failures += (b"[]", b'{"result": 5}')
        for failure in failures:
            with self.subTest(failure=failure):
                self.net.search = failure
                with self.assertRaises(net.FetchError):
                    self.search("beispiel")

    def test_odd_entries_are_left_out(self) -> None:
        entries: list[Any] = [1, None, "x", {}, {"symbol": 5, "type": "ADR"}, {"symbol": "OHNE"}]
        entries += [
            {"symbol": "GUT1", "type": "ADR"},
            {"symbol": "GUT2", "type": "ETP", "description": 7},
        ]
        entries += [
            {"symbol": "ZU-LANGES-SYMBOL", "type": "ADR"},
            {"symbol": "GUT3\n", "type": "ADR"},
        ]
        self.net.search = json.dumps({"result": entries}).encode()
        expected = [{"value": "GUT1", "label": ""}, {"value": "GUT2", "label": ""}]
        self.assertEqual(self.search("gut")["results"], expected)
        self.net.search = b"{}"
        self.assertEqual(self.search("gut"), {"results": []})

    def test_other_settings_have_no_search(self) -> None:
        with self.assertRaises(ValueError):
            self.search("beispiel", key="currency")


class KeySecrecyTest(support.StocksCase):
    """The access key is part of every address. No error may carry it out of the plugin."""

    def assert_error_without_key(self, failure: Any) -> None:
        self.net.search = failure
        try:
            source.search(
                {"key": "symbols", "query": "beispiel", "settings": {"key": KEY}, "context": {}}
            )
        except net.FetchError as error:
            text = traceback.format_exc() + repr(error) + str(error.args)
            self.assertNotIn(KEY, text)
            self.assertIsNone(error.__cause__)
            self.assertTrue(error.__suppress_context__)
        else:
            self.fail("the search did not raise")

    def test_errors_of_the_search_do_not_carry_the_address(self) -> None:
        address = f"{FINNHUB}/search?exchange=US&q=beispiel"
        self.assert_error_without_key(500)
        self.assert_error_without_key(urllib.error.URLError(f"cannot open {address}"))
        self.assert_error_without_key(ValueError(f"unknown url type: {address}"))
        self.assert_error_without_key(b"no JSON " + KEY.encode())

    def test_kind_of_failure_is_kept(self) -> None:
        cases: tuple[tuple[Any, int | None, bool], ...] = (
            (429, 429, False),
            (urllib.error.URLError("no network"), None, True),
            (TimeoutError(), None, True),
            (b"<html>", None, False),
        )
        for failure, status, offline in cases:
            self.net.rate = failure
            with self.assertRaises(net.FetchError) as raised:
                net.get_json(support.RATE)
            self.assertEqual((raised.exception.status, raised.exception.offline), (status, offline))
