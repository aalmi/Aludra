"""The answers in tests/data are invented: no report, picture or credit of a real source."""

from __future__ import annotations

import json
import re
import unittest

from plugins.news import feeds
from plugins.news.tests import support

FEEDS = (
    "heise-top-atom.xml",
    "bbc-arabic-rss.xml",
    "france24-arabic-rss.xml",
)
ADDRESS = re.compile(r"https?://[^\"'<> ]+")
NUMBER_ID = re.compile(r"<id>http://heise\.de/-\d+</id>")  # a bare number. The link follows it
# Every address of a report or a picture carries this word. The sources never use it, so an
# answer copied from a real source fails here. (Their terms forbid publishing their reports,
# docs/data-sources.md.)
MARK = "beispiel"
INVENTED_CREDIT = "Beispielagentur"


class RecordingsTest(unittest.TestCase):
    """What a reader of the repository gets to see of the sources is made up."""

    def assert_invented(self, text: str, where: str) -> None:
        addresses = ADDRESS.findall(text)
        self.assertTrue(addresses, where)
        for address in addresses:
            self.assertIn(MARK, address, where)

    def test_entries_of_tagesschau_are_invented(self) -> None:
        answer = json.loads(support.recorded("tagesschau-homepage.json"))
        self.assertEqual(len(answer["news"]), 3)
        for entry in answer["news"]:
            self.assert_invented(json.dumps(entry), entry["title"])
            self.assertEqual(entry["teaserImage"]["copyright"], INVENTED_CREDIT)

    def test_entries_of_the_feeds_are_invented(self) -> None:
        for name in FEEDS:
            document = support.recorded(name).decode()
            entries = re.findall(r"<(item|entry)>(.*?)</\1>", document, re.DOTALL)
            self.assertEqual(len(entries), 3, name)
            for _, entry in entries:
                self.assert_invented(NUMBER_ID.sub("", entry), name)

    def test_invented_feeds_are_still_read_as_feeds(self) -> None:
        for name in FEEDS:
            root = feeds.parse(support.recorded(name))
            entries = list(root.iter("item")) + list(root.iter(feeds.ATOM + "entry"))
            self.assertEqual(len(entries), 3, name)
