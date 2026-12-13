"""Place names: only the rounded position leaves the device, and new names are written together."""

from __future__ import annotations

import json
import threading
import time
import unittest
from typing import Any
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from service.frame_service import net
from service.frame_service.photos import places as places_module
from service.frame_service.photos.places import Pace, PlaceNames
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until


class PlacesCase(unittest.TestCase):
    """A cache of place names with its worker, asking a stand-in for `net.get_json`."""

    def setUp(self) -> None:
        folder = temp_dir(self)
        self.asked: list[str] = []
        patch = mock.patch.object(net, "get_json", side_effect=self.answer)
        patch.start()
        self.addCleanup(patch.stop)
        window = WriteWindow(active=False)
        self.store = folder / "place-names.json"
        stores = self.store, folder / "place-requests.json"
        pace = Pace(spacing_s=0.0, per_day=100, retry_base_s=1.0)
        self.places = PlaceNames(*stores, window, "http://source.invalid/reverse", pace, self.de)
        # the worker is an endless loop that ends with the process
        threading.Thread(target=self.places.run, daemon=True).start()

    @staticmethod
    def de() -> tuple[str, str]:
        return "de", "de"

    def answer(self, url: str, **_limits: Any) -> dict[str, Any]:
        self.asked.append(url)
        return {"address": {"town": "Musterstadt", "country_code": "de"}}

    def stored(self) -> dict[str, str]:
        if not self.store.exists():
            return {}
        content: dict[str, str] = json.loads(self.store.read_text(encoding="utf-8"))
        return content


class RoundedPositionTest(PlacesCase):
    """The service is asked for the grid point of the region, never for the photo's position."""

    def position_asked(self) -> tuple[str, str]:
        query = parse_qs(urlsplit(self.asked[-1]).query)
        return query["lat"][0], query["lon"][0]

    def test_position_of_the_photo_is_rounded_to_its_region(self) -> None:
        # what the capture data hold: five decimals, about a metre
        self.assertEqual(self.places.name_for(48.13743, 11.57549, 5), "Musterstadt")
        self.assertEqual(self.position_asked(), ("48.14", "11.58"))
        self.assertEqual(self.places.name_for(-33.86882, -151.20929, 5), "Musterstadt")
        self.assertEqual(self.position_asked(), ("-33.87", "-151.21"))
        self.assertEqual(len(self.asked), 2)

    def test_whole_url_holds_no_finer_position(self) -> None:
        self.places.name_for(52.51627, 13.37769, 5)
        self.assertNotIn("51627", self.asked[-1])
        self.assertNotIn("37769", self.asked[-1])
        self.assertNotIn("52.516", self.asked[-1])


class WritingTogetherTest(PlacesCase):
    """Every write opens the write-protected system: names are written in groups."""

    def setUp(self) -> None:
        for name, value in (("SAVE_EVERY", 3), ("SAVE_AFTER_S", 0.6)):
            patch = mock.patch.object(places_module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        super().setUp()

    def test_written_after_a_number_of_names(self) -> None:
        with mock.patch.object(places_module, "SAVE_AFTER_S", 600.0):  # no timer can do it
            for number in range(3):
                self.assertEqual(self.places.name_for(float(number), 0.0, 5), "Musterstadt")
                if number < 2:
                    self.assertEqual(self.stored(), {}, "not after every name")
            self.assertEqual(len(wait_until(self.stored, timeout=30)), 3)

    def test_written_some_time_after_the_first_new_name(self) -> None:
        self.places.name_for(1.0, 1.0, 5)
        self.assertEqual(self.stored(), {})
        self.assertEqual(wait_until(self.stored, timeout=5), {"1.00,1.00": "Musterstadt"})

    def test_closing_writes_what_is_new(self) -> None:
        with mock.patch.object(places_module, "SAVE_AFTER_S", 600.0):
            self.places.name_for(2.0, 2.0, 5)
            time.sleep(0.2)  # a write would show up now
            self.assertEqual(self.stored(), {})
            self.places.close()
        self.assertEqual(self.stored(), {"2.00,2.00": "Musterstadt"})


if __name__ == "__main__":
    unittest.main()
