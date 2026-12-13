"""Local stand-ins for every network source of the service.

One HTTP server answers for weather, air quality, news, waste collection, stock quotes,
exchange rate, place names and place search. Tests can break or slow down single sources,
replace their answers and read back which requests arrived.
"""

from __future__ import annotations

import json
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from tests.lib.fixtures import STOCK_KEY, STREET_ID, STREET_NAME

NEWS_IMAGE = "https://example.invalid/bild.jpg"
PLACE_NAME = "Teststadt"
SLOW_SECONDS = 3.0
QUOTES = {"AAPL": (268.42, 1.36), "GOOGL": (301.15, -0.82), "NVDA": (187.9, 2.41)}
STOCK_SEARCH = [
    {"description": "APPLE INC", "symbol": "AAPL", "type": "Common Stock"},
    {"description": "APPLE HOSPITALITY REIT INC", "symbol": "APLE", "type": "REIT"},
    {"description": "APPLE INC", "symbol": "APC.DE", "type": "Common Stock"},
]


def _news_item(number: int, source: str) -> dict[str, Any]:
    return {
        "title": f"{source} Meldung {number}",
        "topline": "Dach",
        "firstSentence": "Text",
        "breakingNews": False,
        "shareURL": f"https://example.invalid/wirtschaft/finanzen/x{number}",
        "teaserImage": {
            "copyright": "c",
            "imageVariants": {"16x9-640": NEWS_IMAGE, "16x9-1280": NEWS_IMAGE},
        },
    }


def _rss(source: str) -> bytes:
    item = '<item><title>{} {}</title><description>Text</description><enclosure url="{}"/></item>'
    items = "".join(item.format(source, number, NEWS_IMAGE) for number in range(6))
    return f'<?xml version="1.0"?><rss><channel>{items}</channel></rss>'.encode()


def _weather() -> dict[str, Any]:
    days = [f"2026-12-{day:02d}" for day in range(1, 8)]
    hours = [f"2026-11-25T{hour:02d}:00" for hour in range(10)]
    return {
        "current": {"temperature_2m": 7.4, "weather_code": 3, "is_day": 1},
        "daily": {
            "time": days,
            "weather_code": [3] * 7,
            "temperature_2m_max": [9.0] * 7,
            "temperature_2m_min": [2.0] * 7,
            "uv_index_max": [1.5] * 7,
        },
        "hourly": {
            "time": hours,
            "temperature_2m": [7.0] * 10,
            "weather_code": [3] * 10,
            "is_day": [1] * 10,
        },
    }


def _stocks(path: str, query: dict[str, list[str]], key: str | None) -> Any:
    if key != STOCK_KEY:  # Finnhub takes the access key in a request header
        return None
    if path.startswith("/finnhub/quote"):
        price, percent = QUOTES.get(query.get("symbol", [""])[0], (100.0, 1.0))
        change = round(price * percent / 100, 2)
        return {"c": price, "d": change, "dp": percent, "h": price + 1, "l": price - 1, "pc": price}
    return {"count": len(STOCK_SEARCH), "result": STOCK_SEARCH}


def _places(query: dict[str, list[str]]) -> dict[str, Any]:
    name = query.get("name", ["Ort"])[0]
    first = {"name": name, "admin1": "Musterland", "country": "Deutschland"}
    second = {"name": f"{name}-Nord", "admin1": "Musterland", "country": "Deutschland"}
    return {
        "results": [
            {**first, "latitude": 50.0, "longitude": 10.0},
            {**second, "latitude": 50.1, "longitude": 10.1},
        ]
    }


def _waste(path: str) -> Any:
    if path.startswith("/abfall/fraktionen"):
        return [{"id": 1, "name": "Restmüll 2 wö.", "farbeRgb": "555555"}]
    if path.startswith("/abfall/strassen/"):
        return [{"datum": f"2026-12-{day:02d}", "bezirk": {"fraktionId": 1}} for day in (1, 15, 29)]
    return [{"id": int(STREET_ID), "name": STREET_NAME}, {"id": 1002, "name": "Marienstraße"}]


def _answer(target: str, key: str | None = None) -> Any:
    """Return the body for a request: JSON-serialisable data, bytes (XML) or None (unknown).

    `key`: the access key of Finnhub the request carried in its header.
    """
    parts = urlsplit(target)
    path, query = parts.path, parse_qs(parts.query)
    if path.startswith("/finnhub/"):
        return _stocks(path, query, key)
    if path.startswith("/abfall/"):
        return _waste(path)
    if path.startswith("/ts/"):
        return {"news": [_news_item(number, target[4:20]) for number in range(12)]}
    if path.startswith("/rss/"):
        return _rss(path[5:])
    fixed: dict[str, Any] = {
        "/nominatim": {"address": {"city": PLACE_NAME, "country_code": "de"}},
        "/wetter": _weather(),
        "/luft": {"current": {"european_aqi": 21, "birch_pollen": 0.4, "grass_pollen": 2.0}},
        "/kurs": {"base": "USD", "quote": "EUR", "rate": 0.9},
        "/geocoding": _places(query),
    }
    return fixed.get(path)


class _Handler(BaseHTTPRequestHandler):
    server: _Server

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - name set by base class
        """Keep the test output free of access logs."""

    def _reply(self, status: int, body: bytes = b"", content_type: str = "text/plain") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """Answer one request of the service according to the current mock state."""
        mock = self.server.mock
        mock.record(self.path)
        if mock.matches(mock.slow, self.path):
            time.sleep(SLOW_SECONDS)
        if mock.matches(mock.broken, self.path):
            self._reply(500)
            return
        replaced = [body for prefix, body in mock.replaced.items() if self.path.startswith(prefix)]
        key = self.headers.get("X-Finnhub-Token")
        answer = replaced[0] if replaced else _answer(self.path, key)
        if answer is None:
            self._reply(401 if self.path.startswith("/finnhub/") else 404)
        elif isinstance(answer, bytes):
            self._reply(200, answer, "application/xml")
        else:
            self._reply(200, json.dumps(answer).encode(), "application/json")


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, mock: MockSources) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.mock = mock

    def server_bind(self) -> None:
        """Bind without the reverse DNS lookup of http.server (slow on some machines)."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]


class MockSources:
    """The mock server. `broken` and `slow` hold path prefixes and may be changed any time.

    `replaced` maps path prefixes to the bytes answered instead of the built-in data.
    """

    def __init__(self) -> None:
        """Start serving on a free loopback port."""
        self.broken: list[str] = []
        self.slow: list[str] = []
        self.replaced: dict[str, bytes] = {}
        self._requests: list[tuple[float, str]] = []
        self._lock = threading.Lock()
        self._started = time.monotonic()
        self._server = _Server(self)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    @staticmethod
    def matches(prefixes: list[str], path: str) -> bool:
        """Tell whether the request path starts with one of the prefixes."""
        return any(path.startswith(prefix) for prefix in prefixes)

    def record(self, path: str) -> None:
        """Remember a request by its path up to the first '&' (enough to tell sources apart)."""
        with self._lock:
            self._requests.append(
                (time.monotonic() - self._started, path.split("&", maxsplit=1)[0][:80])
            )

    def requests(self, containing: str = "") -> list[tuple[float, str]]:
        """Return (seconds since start, shortened path) of all requests seen so far."""
        with self._lock:
            return [entry for entry in self._requests if containing in entry[1]]

    def environment(self) -> dict[str, str]:
        """Return the ALUDRA_* variables that point the service at this mock."""
        base = self.url
        return {
            "ALUDRA_FINNHUB": f"{base}/finnhub",
            "ALUDRA_EXCHANGE_RATE": f"{base}/kurs",
            "ALUDRA_WASTE": f"{base}/abfall",
            "ALUDRA_WASTE_TOWN": "42",
            "ALUDRA_TAGESSCHAU": f"{base}/ts/homepage",
            "ALUDRA_TAGESSCHAU_W": f"{base}/ts/wirtschaft",
            "ALUDRA_TAGESSCHAU_N": f"{base}/ts/news?",
            "ALUDRA_RSS_TECH": f"{base}/rss/tech",
            "ALUDRA_RSS_BBC": f"{base}/rss/bbc",
            "ALUDRA_RSS_F24": f"{base}/rss/f24",
            "ALUDRA_NOMINATIM": f"{base}/nominatim",
            "ALUDRA_WEATHER": f"{base}/wetter",
            "ALUDRA_AIR": f"{base}/luft",
            "ALUDRA_TEST_GEOCODING": f"{base}/geocoding",
            "ALUDRA_GEOCODING": f"{base}/geocoding",
        }

    def close(self) -> None:
        """Stop the server."""
        self._server.shutdown()
        self._server.server_close()
