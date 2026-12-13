"""The plugin against answers the real source gave, and (on request) against the source itself.

`tests/data/recorded/` holds answers of creativecommons.tankerkoenig.de recorded on 28 November
2026 with the demo key its documentation names (00000000-0000-0000-0000-000000000002) at the
place of its own example request (Berlin, Alexanderplatz: public stations, no place of a user),
and its refusals of a key it does not know and of one in the wrong form. The demo key answers
with real stations and invented prices.

`ALUDRA_CONTRACT=1` also asks the source itself with the demo key and checks that the answer still
has the recorded form (needs the internet, ./check and the workflows never set it). Without it the
contract is not loaded at all rather than skipped: it needs no secret, but a run that asked a
public service at every push would hang on its moods, and `--strict` fails on every skip.
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from typing import Any

from frame_kit import net

from plugins.fuel import tankerkoenig
from plugins.fuel.tests import support
from tests.lib import plugin_testing

RECORDED = Path(__file__).with_name("data") / "recorded"
DEMO_KEY = "00000000-0000-0000-0000-000000000002"
ALEXANDERPLATZ = (52.521, 13.438)
STATION_FIELDS = {"id", "name", "brand", "street", "place", "lat", "lng", "dist"}
STATION_FIELDS |= {"diesel", "e5", "e10", "isOpen", "houseNumber", "postCode"}


def recorded(name: str) -> bytes:
    """Return an answer the real source gave."""
    return (RECORDED / name).read_bytes()


class RecordedAnswers(support.FuelCase):
    """What the source really sends is read as the plugin expects."""

    def test_list_of_the_source_becomes_stations(self) -> None:
        plugin_testing.replace_network(self, lambda *_: recorded("list-demo-key.json"))
        found = tankerkoenig.stations(*ALEXANDERPLATZ, 1.5, DEMO_KEY)
        self.assertEqual(len(found), 2)
        nearest = found[0]
        self.assertEqual(nearest["street"], "Margarete-Sommer-Str. 2")
        self.assertEqual((nearest["post_code"], nearest["distance_km"]), ("10407", 1.1))
        self.assertEqual((nearest["diesel"], nearest["open"]), (1.009, False))
        self.assertEqual(found[1]["street"], "Holzmarktstraße 12/14")

    def test_both_refusals_of_a_key_are_said_as_such(self) -> None:
        for name in ("refused-unknown-key.json", "refused-malformed-key.json"):
            self.net.answer = recorded(name)
            self.assertEqual(self.fetch()["data"]["error"], "key_rejected", name)


class Contract(unittest.TestCase):
    """The real source still answers in the recorded form."""

    def ask(self, key: str) -> Any:
        query = f"lat={ALEXANDERPLATZ[0]}&lng={ALEXANDERPLATZ[1]}&rad=1.5&sort=dist&type=all"
        url = f"{tankerkoenig.BASE_URL}/list.php?{query}&apikey={key}"
        return json.loads(net.get_bytes(url))

    def test_list_has_the_recorded_form(self) -> None:
        answer = self.ask(DEMO_KEY)
        expected = json.loads(recorded("list-demo-key.json"))
        self.assertEqual(set(answer), set(expected))
        self.assertTrue(answer["ok"])
        for station in answer["stations"]:
            self.assertEqual(set(station), STATION_FIELDS)

    def test_refusal_has_the_recorded_form(self) -> None:
        answer = self.ask("12345678-1234-1234-1234-123456789abc")
        self.assertEqual(answer, json.loads(recorded("refused-unknown-key.json")))


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the recorded answers, and the contract only when asked for (module docstring)."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    chosen = (
        (RecordedAnswers, Contract) if os.environ.get("ALUDRA_CONTRACT") else (RecordedAnswers,)
    )
    return unittest.TestSuite(loader.loadTestsFromTestCase(case) for case in chosen)
