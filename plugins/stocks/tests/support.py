"""Stand-ins for Finnhub and the rate source: invented answers instead of the internet."""

from __future__ import annotations

import json
import os
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from plugins.stocks import source
from tests.lib import plugin_testing

DATA = Path(__file__).with_name("data")
KEY = "testkey"
FINNHUB = "https://finnhub.io/api/v1"
RATE = "https://api.frankfurter.dev/v2/providers/ecb/rate/usd/eur"
SHARES = [
    {"value": "BSPA", "label": "Beispiel Ag"},
    {"value": "MUSA", "label": "Muster Holding"},
    {"value": "PRB1", "label": ""},
]


def rate_answer(rate: object, base: str = "USD", quote: str = "EUR") -> bytes:
    """Return an answer of the rate source for one pair of currencies."""
    return json.dumps({"date": "2026-11-24", "base": base, "quote": quote, "rate": rate}).encode()


def invented(name: str) -> bytes:
    """Return an answer written after the documented shape of a source."""
    return (DATA / name).read_bytes()


class FakeNet:
    """Answers requests like the sources would and notes them."""

    def __init__(self) -> None:
        """Start with a price for every symbol, a rate and search results."""
        self.requests: list[str] = []
        self.keys: list[str | None] = []  # the access key each request carried in its header
        self.quotes: dict[str, bytes | int | Exception] = {}
        self.quote: bytes | int | Exception = invented("quote.json")
        self.rate: bytes | int | Exception = invented("rate.json")
        self.search: bytes | int | Exception = invented("search.json")

    def download(
        self, url: str, limit_bytes: int, _timeout: float, _hosts: Any, headers: Any
    ) -> bytes:
        """Stand in for the download of the kit. An int as answer means that HTTP status."""
        self.requests.append(url)
        self.keys.append(headers.get("X-Finnhub-Token"))
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        answer = self.rate
        if parts.path.endswith("/quote"):
            answer = self.quotes.get(query["symbol"][0], self.quote)
        elif parts.path.endswith("/search"):
            answer = self.search
        if "finnhub" in url and headers.get("X-Finnhub-Token") != KEY:
            answer = 401
        return plugin_testing.given(answer, url, limit_bytes)

    def quote_requests(self) -> list[str]:
        """Return the symbols whose quote was requested, in order."""
        symbols = [parse_qs(urlsplit(url).query).get("symbol") for url in self.requests]
        return [symbol[0] for symbol in symbols if symbol]


class StocksCase(unittest.TestCase):
    """A test with a fake network, a standing clock and no ALUDRA_* redirection."""

    def setUp(self) -> None:
        """Replace the network helper and clear what could redirect the sources."""
        self.net = FakeNet()
        self.now = 1_795_600_000
        kept = {key: value for key, value in os.environ.items() if not key.startswith("ALUDRA_")}
        for patch in (
            mock.patch.dict(os.environ, kept, clear=True),
            mock.patch.object(time, "time", lambda: float(self.now)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        plugin_testing.replace_network(self, self.net.download)

    def request(
        self, previous: Any = None, changed: bool = False, **settings: Any
    ) -> dict[str, Any]:
        """Return a request as the service sends it, with usable settings unless given."""
        chosen = {"key": KEY, "symbols": SHARES, "currency": "eur", **settings}
        return {
            "settings": chosen,
            "context": {},
            "previous": previous,
            "changed": changed,
            "files_dir": "/nonexistent",
        }

    def fetch(self, previous: Any = None, changed: bool = False, **settings: Any) -> dict[str, Any]:
        """Run the plugin once and forget the requests of earlier runs."""
        self.net.requests.clear()
        result = source.fetch(self.request(previous, changed, **settings))
        self.assertNotIn(KEY, json.dumps(result))
        return result

    def later(self, data: dict[str, Any], seconds: int) -> dict[str, Any]:
        """Let time pass and return a copy of `data` as the service would hand it back."""
        self.now += seconds
        copy: dict[str, Any] = json.loads(json.dumps(data))
        return copy
