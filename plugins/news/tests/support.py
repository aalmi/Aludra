"""Stand-ins for the sources of the news plugin: invented answers instead of the internet."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import unittest
from collections.abc import Collection
from pathlib import Path
from typing import Any
from unittest import mock

from frame_kit import net

from plugins.news import budget, catalog, refused, source
from tests.lib import plugin_testing

DATA = Path(__file__).with_name("data")
HOME = "https://www.tagesschau.de/api2u/homepage"
SECTIONS = "https://www.tagesschau.de/api2u/news/?"
ECONOMY = SECTIONS + "ressort=wirtschaft"
HEISE = "https://www.heise.de/rss/heise-top-atom.xml"
BBC = "https://feeds.bbci.co.uk/arabic/rss.xml"
FRANCE24 = "https://www.france24.com/ar/rss"
# The smallest thing that begins like a JPEG file and tells its size (64 x 48 in the frame
# header). No test decodes it.
SIZELESS_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + bytes(9) + b"\xff\xd9"
JPEG = SIZELESS_JPEG[:-2] + b"\xff\xc0\x00\x11\x08\x00\x30\x00\x40\x03" + bytes(9) + b"\xff\xd9"
PICTURE_ENDINGS = (".jpg", ".jpeg", ".png", ".webp")


def recorded(name: str) -> bytes:
    """Return an invented answer in the real shape of a source (tests/data)."""
    return (DATA / name).read_bytes()


def tagesschau_entry(number: int, **changes: Any) -> dict[str, Any]:
    """Return an invented entry in the shape of tagesschau.de."""
    picture = f"https://images.tagesschau.de/image/test/{number}/16x9-"
    entry = {
        "title": f"Meldung {number}",
        "topline": "Dachzeile",
        "firstSentence": "Erster Satz.",
        "breakingNews": False,
        "shareURL": f"https://www.tagesschau.de/inland/meldung-{number}.html",
        "teaserImage": {
            "copyright": "Beispielagentur",
            "imageVariants": {"16x9-640": picture + "640.jpg", "16x9-1280": picture + "1280.jpg"},
        },
    }
    entry.update(changes)
    return entry


def tagesschau_answer(entries: list[Any]) -> bytes:
    """Return an answer of tagesschau.de with these entries."""
    return json.dumps({"news": entries}).encode()


def rss(count: int, name: str = "Meldung", host: str = "s.france24.com") -> bytes:
    """Return an invented RSS feed with `count` items, each with a picture."""
    item = (
        "<item><title>{name} {number}</title><description>Text {number}</description>"
        '<enclosure url="https://{host}/{name}-{number}.jpg"/></item>'
    )
    items = "".join(item.format(name=name, number=number, host=host) for number in range(count))
    return f'<?xml version="1.0"?><rss><channel>{items}</channel></rss>'.encode()


class FakeNet:
    """Answers requests from a table and notes them. Pictures get a tiny JPEG."""

    def __init__(self) -> None:
        """Start with the invented answers of all sources."""
        self.requests: list[str] = []
        self.pictures: plugin_testing.Answer = JPEG
        self.answers: dict[str, plugin_testing.Answer] = {
            HOME: recorded("tagesschau-homepage.json"),
            SECTIONS: recorded("tagesschau-homepage.json"),
            HEISE: recorded("heise-top-atom.xml"),
            BBC: recorded("bbc-arabic-rss.xml"),
            FRANCE24: recorded("france24-arabic-rss.xml"),
        }

    def download(
        self,
        url: str,
        limit_bytes: int,
        timeout_s: float = net.TIMEOUT_S,
        redirect_hosts: Collection[str] = (),
    ) -> bytes:
        """Stand in for the download of the kit: the longest beginning of the address answers."""
        del timeout_s, redirect_hosts  # no test waits, no stand-in redirects
        self.requests.append(url)
        answer: plugin_testing.Answer = self.pictures
        if not url.endswith(PICTURE_ENDINGS):
            prefixes = sorted((key for key in self.answers if url.startswith(key)), key=len)
            answer = self.answers[prefixes[-1]] if prefixes else plugin_testing.offline()
        return plugin_testing.given(answer, url, limit_bytes)

    def fail(self, *addresses: str) -> None:
        """Let requests to these addresses fail as without network."""
        for address in addresses:
            self.answers[address] = plugin_testing.offline()

    def fail_all_sources(self) -> None:
        """Let every source fail. Pictures still answer."""
        self.fail(*self.answers)

    def source_requests(self) -> list[str]:
        """Return the requests that went to sources, not to pictures."""
        return [url for url in self.requests if not url.endswith(PICTURE_ENDINGS)]

    def picture_requests(self) -> list[str]:
        """Return the requests for pictures."""
        return [url for url in self.requests if url.endswith(PICTURE_ENDINGS)]


class FakeClock:
    """Clocks that only move when a test says so (a test must not depend on a second passing)."""

    def __init__(self) -> None:
        """Start at an arbitrary time."""
        self.now = 1000.0
        self.unix = 1_795_600_000.0

    def monotonic(self) -> float:
        """Stand in for `time.monotonic`."""
        return self.now

    def time(self) -> float:
        """Stand in for `time.time`."""
        return self.unix


class NewsCase(unittest.TestCase):
    """A test with fake network, standing clock, empty directory and no ALUDRA_* redirection."""

    def setUp(self) -> None:
        """Replace the network helper and clear what could redirect the sources."""
        self.net = FakeNet()
        self.clock = FakeClock()
        self.files_dir = Path(tempfile.mkdtemp(prefix="news-test-"))
        self.addCleanup(shutil.rmtree, self.files_dir, ignore_errors=True)
        kept = {key: value for key, value in os.environ.items() if not key.startswith("ALUDRA_")}
        for patch in (
            mock.patch.dict(os.environ, kept, clear=True),
            mock.patch.object(time, "time", self.clock.time),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        plugin_testing.replace_network(self, self.net.download)

    def request(
        self, previous: Any = None, sources: Collection[str] = (), **settings: Any
    ) -> dict[str, Any]:
        """Return a request as the service sends it: every source chosen, unless `sources` says."""
        chosen = {"sources": chosen_sources(*(sources or ALL_SOURCES)), "category": "headlines"}
        return {
            "settings": {**chosen, **settings},
            "context": {},
            "previous": previous,
            "changed": False,
            "files_dir": str(self.files_dir),
        }

    def fetch(
        self, previous: Any = None, sources: Collection[str] = (), **settings: Any
    ) -> dict[str, Any]:
        """Run the plugin once and forget the requests of earlier runs."""
        self.net.requests.clear()
        return source.fetch(self.request(previous, sources, **settings))

    def data(
        self, previous: Any = None, sources: Collection[str] = (), **settings: Any
    ) -> dict[str, Any]:
        """Run the plugin once and return its `data`."""
        data: dict[str, Any] = self.fetch(previous, sources, **settings)["data"]
        return data


# The sources of before the catalog. A test of other things has all of them chosen, every
# section of tagesschau.de but the regional ones.
TAGESSCHAU: tuple[str, ...] = ("tagesschau-headlines", "tagesschau-business", "tagesschau-sports")
TAGESSCHAU += ("tagesschau-world", "tagesschau-science")
FEEDS = ("heise-tech", "bbc-arabic", "france24-arabic")
ALL_SOURCES = (*TAGESSCHAU, *FEEDS)
BUDGET_FILE = budget.file_name("tagesschau")


def chosen_sources(*ids: str) -> list[dict[str, str]]:
    """Return the value of the setting `sources` with these sources of the catalog."""
    names = catalog.by_id()
    return [{"value": source_id, "label": names[source_id].operator.name} for source_id in ids]


def stored_pictures(directory: Path) -> set[str]:
    """Return the names in the folder of the plugin without the notes of the plugin."""
    return {path.name for path in directory.iterdir()} - {BUDGET_FILE, refused.FILE_NAME}


def items_of(data: dict[str, Any], source_id: str) -> list[dict[str, Any]]:
    """Return the items one source delivered, from the lists of the categories."""
    lists = data["categories"].values()
    return [item for items in lists for item in items if item["feed"] == source_id]


def aged(data: dict[str, Any], seconds: int, *source_ids: str) -> dict[str, Any]:
    """Return a copy of `data` in which these sources (default: all) were fetched earlier."""
    copy: dict[str, Any] = json.loads(json.dumps(data))
    for source_id in source_ids or tuple(copy["fetched"]):
        if copy["fetched"][source_id] is not None:
            copy["fetched"][source_id] -= seconds
    for items in copy["categories"].values():
        for item in items:  # each item carries the time of its source as well
            item["fetched"] = copy["fetched"][item["feed"]]
    return copy


def now() -> int:
    """Return the current time in Unix seconds (in a `NewsCase`: of its standing clock)."""
    return int(time.time())


NOTES = {code: f"Text {code}" for code in catalog.LANGUAGES}


def invented() -> dict[str, Any]:
    """Return a small catalog that keeps every rule, to be broken one rule at a time."""
    terms = {
        "read": "2026-12-07",
        "address": "https://nachrichten.example/bedingungen",
        "verdict": "allowed_with_condition",
        "pictures": "unclear",
        "private_only": True,
        "section": "Beispielnachrichten",
    }
    operator = {"name": "Beispiel", "pictures": False, "hosts": ["feed.example"], "terms": terms}
    source = {
        "id": "beispiel-headlines",
        "operator": "beispiel",
        "site": "nachrichten.example",
        "reader": "feed",
        "address": "https://feed.example/rss",
        "language": "de",
        "countries": ["DE"],
        "category": "headlines",
        "max_items": 10,
        "limit_bytes": 1_000_000,
    }
    return {"operators": {"beispiel": {**operator, "note": dict(NOTES)}}, "sources": [source]}
