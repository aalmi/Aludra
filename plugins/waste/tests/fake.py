"""What the tests of the plugin `waste` share: a fake network and fixed surroundings."""

from __future__ import annotations

import calendar
import copy
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from frame_kit import net

from plugins.waste import source

DATA = Path(__file__).parent / "data"
BASE = "https://muster-abfallapp.regioit.de/abfall-app-muster/rest"
TOWN = {"value": "101", "label": "Musterstadt"}
STREET = {"value": "1014", "label": "Musterstraße"}
NOW = calendar.timegm((2026, 11, 25, 11, 0, 0))  # 12:00 in Berlin
DAY_S = 86400


def recorded(name: str) -> Any:
    """Return an invented answer of the source."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class FakeSource:
    """Stands in for the network: answers by the end of the address and notes the requests."""

    def __init__(self) -> None:
        """Start with the invented answers of `tests/data`."""
        self.answers: dict[str, Any] = {
            "/fraktionen": recorded("kinds.json"),
            "/termine": recorded("dates.json"),
            "/strassen": recorded("streets.json"),
            "/orte": recorded("towns.json"),
        }
        self.requests: list[tuple[str, int]] = []
        self.timeouts: list[float] = []

    def get_json(
        self, url: str, *, limit_bytes: int = net.LIMIT_BYTES, timeout_s: float = net.TIMEOUT_S
    ) -> Any:
        """Answer like `net.get_json`: return the document or raise what was put in its place."""
        self.requests.append((url, limit_bytes))
        self.timeouts.append(timeout_s)
        answer = next(value for end, value in self.answers.items() if url.endswith(end))
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)

    def urls(self) -> list[str]:
        """Return the addresses asked for so far."""
        return [url for url, _ in self.requests]


class WasteTest(unittest.TestCase):
    """Base: Berlin's time zone, a clock that stands still, a fake network, an empty folder."""

    def setUp(self) -> None:
        """Fix time zone and clock, replace the network, create the folder for files."""
        self.fake = FakeSource()
        self.now: float = NOW
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files_dir = Path(folder.name)
        zone = mock.patch.dict(os.environ, {"TZ": "Europe/Berlin"})
        zone.start()
        os.environ.pop("ALUDRA_WASTE", None)
        os.environ.pop("ALUDRA_WASTE_TOWN", None)
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(zone.stop)
        for patch in (
            mock.patch.object(net, "get_json", self.fake.get_json),
            mock.patch.object(time, "time", self.clock),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def clock(self) -> float:
        """Return the time the test has set."""
        return self.now

    def request(self, **settings: Any) -> dict[str, Any]:
        """Return what `fetch` and `search` share of a request. Settings can be replaced."""
        chosen = {"provider": "muster", "town": TOWN, "street": STREET, **settings}
        return {"settings": chosen, "context": {}, "files_dir": str(self.files_dir)}

    def fetch(self, **settings: Any) -> dict[str, Any]:
        """Call `fetch` of the plugin."""
        return source.fetch({**self.request(**settings), "previous": None, "changed": False})

    def search(self, key: str, query: str, **settings: Any) -> dict[str, Any]:
        """Call `search` of the plugin."""
        return source.search({**self.request(**settings), "key": key, "query": query})

    def labels(self, key: str, query: str) -> list[str]:
        """Return the names a search finds."""
        return [result["label"] for result in self.search(key, query)["results"]]
