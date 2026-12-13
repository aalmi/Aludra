"""Stand-in for Tankerkönig: answers written after its documentation instead of the internet."""

from __future__ import annotations

import json
import os
import random
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from plugins.fuel import source
from tests.lib import plugin_testing

DATA = Path(__file__).with_name("data")
KEY = "testkey"
LIST = "https://creativecommons.tankerkoenig.de/json/list.php"
BERLIN = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
NOW = 1_795_600_000


def station_id(number: int) -> str:
    """Return the id of invented station `number` in the form the source uses."""
    return f"00000000-0000-4000-8000-{number:012d}"


def invented(name: str) -> bytes:
    """Return an answer written after the documented shape of the source."""
    return (DATA / name).read_bytes()


def listing(stations: list[dict[str, Any]]) -> bytes:
    """Return the answer of the source holding these stations."""
    return json.dumps({"ok": True, "status": "ok", "stations": stations}).encode()


def entry(number: int, **fields: Any) -> dict[str, Any]:
    """Return a station as the source sends it. Every field can be replaced."""
    station = {
        "id": station_id(number),
        "name": f"Tankstelle {number}",
        "brand": "Beispiel",
        "street": "Musterweg",
        "houseNumber": str(number),
        "postCode": 10115,
        "place": "Berlin",
        "lat": 52.52,
        "lng": 13.4,
        "dist": number / 10,
        "diesel": 1.599,
        "e5": 1.759,
        "e10": 1.699,
        "isOpen": True,
    }
    return {**station, **fields}


class FakeNet:
    """Answers requests like the source would and notes them."""

    def __init__(self) -> None:
        """Start with the invented stations in Berlin."""
        self.requests: list[str] = []
        self.answer: bytes | int | Exception = invented("list.json")

    def download(self, url: str, limit_bytes: int, *_options: Any) -> bytes:
        """Stand in for the download of the kit. An int as answer means that HTTP status."""
        self.requests.append(url)
        answer = self.answer
        if parse_qs(urlsplit(url).query).get("apikey") != [KEY]:
            answer = invented("refused-key.json")
        return plugin_testing.given(answer, url, limit_bytes)


class FuelCase(unittest.TestCase):
    """A test with a fake network, a standing clock, no random part and a folder for files."""

    def setUp(self) -> None:
        """Replace network, clock and chance, and clear what could redirect the source."""
        self.net = FakeNet()
        self.now = NOW
        self.jitter = 0
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files_dir = Path(folder.name)
        kept = {key: value for key, value in os.environ.items() if not key.startswith("ALUDRA_")}
        for patch in (
            mock.patch.dict(os.environ, kept, clear=True),
            mock.patch.object(time, "time", lambda: float(self.now)),
            mock.patch.object(random, "randrange", lambda _stop: self.jitter),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        plugin_testing.replace_network(self, self.net.download)

    def request(self, **settings: Any) -> dict[str, Any]:
        """Return what `fetch` and `search` share of a request. Settings can be replaced."""
        place = settings.pop("place", BERLIN)
        chosen = {
            "key": KEY,
            "fuel": "e5",
            "radius_km": 5,
            "sort": "price",
            "favourite": None,
            **settings,
        }
        return {
            "settings": chosen,
            "context": {"place": place, "language": "de"},
            "files_dir": str(self.files_dir),
        }

    def fetch(self, previous: Any = None, changed: bool = False, **settings: Any) -> dict[str, Any]:
        """Run the plugin once and forget the requests of earlier runs."""
        self.net.requests.clear()
        kept = settings.pop("kept", None)
        usual = {"previous": previous, "changed": changed, "kept": kept}
        result = source.fetch({**self.request(**settings), **usual})
        self.assertNotIn(KEY, json.dumps(result))
        return result

    def search(self, text: str, setting: str = "favourite", **settings: Any) -> dict[str, Any]:
        """Call `search` of the plugin for a setting."""
        self.net.requests.clear()
        return source.search({**self.request(**settings), "key": setting, "query": text})

    def later(self, data: dict[str, Any], seconds: int) -> dict[str, Any]:
        """Let time pass and return a copy of `data` as the service would hand it back."""
        self.now += seconds
        copy: dict[str, Any] = json.loads(json.dumps(data))
        return copy
