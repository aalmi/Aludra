"""What the cache of place names takes from an answer of its source, and for how long."""

from __future__ import annotations

import contextlib
import io
import json
import time
import unittest
from typing import ClassVar
from unittest import mock

from service.frame_service.photos import places as places_module
from service.tests.test_places import WAIT_S, PlacesCase
from tests.lib.waiting import wait_until


class AnswerTest(PlacesCase):
    """Only what the source said is kept: a name, or that it knows none."""

    def test_nothing_found_is_kept_for_a_while_only(self) -> None:
        self.mock.replaced = {"/nominatim": b'{"error": "Unable to geocode"}'}
        self.assertEqual(self.places.name_for(4.0, 4.0, 5), "")
        wait_until(lambda: len(self.stored()) == 1, timeout=5)
        learnt = self.stored()["4.00,4.00"]
        self.assertAlmostEqual(float(learnt), time.time(), delta=60)
        self.assertEqual((self.places.name_for(4.0, 4.0, 5), self.lookups()), ("", 1))
        restarted = self.new_places()
        self.assertEqual(restarted.name_for(4.0, 4.0), "", "known after a restart")
        self.assertEqual(restarted._waiting, {})
        self.answer(town="Neuort", country_code="de")
        month = (places_module.NOTHING_FOUND_DAYS + 1) * 86400
        for clock in (time.time() + month, time.time() - month):
            with mock.patch.object(time, "time", return_value=clock):
                self.assertIsNone(self.places._known("4.00,4.00"), "asked again")
        with mock.patch.object(time, "time", return_value=time.time() + month):
            self.assertEqual(self.places.name_for(4.0, 4.0, 5), "Neuort")
        wait_until(lambda: self.stored() == {"4.00,4.00": "Neuort"}, timeout=5)
        self.assertEqual(self.stored(), {"4.00,4.00": "Neuort"})

    def test_answer_that_is_none_of_the_source_is_a_failure(self) -> None:
        """A mistyped service of one's own or an outage never stands for "no name there"."""
        for answer in (b"{}", b'{"error": "not found"}', b'{"address": "x"}', b"[]", b"7"):
            with self.assertRaises(ValueError, msg=answer):
                places_module.name_in(json.loads(answer), "de")
        self.mock.replaced = {"/nominatim": b'{"error": {"code": 404}}'}
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.places.name_for(5.0, 5.0, 5), "")
        self.assertIn("place name: ", output.getvalue())
        self.assertEqual((self.stored(), self.places._nothing), ({}, {}))
        self.answer(town="Musterstadt", country_code="de")
        found = wait_until(lambda: self.places.name_for(5.0, 5.0, WAIT_S) == "Musterstadt", 10)
        self.assertTrue(found, "after the pause the region is asked again")

    def test_names_are_short_single_lines(self) -> None:
        long_name = "Ort\n mit\x00 Umbruch " + "x" * 500
        found = places_module.name_in({"address": {"city": long_name, "country": "y" * 500}}, "de")
        self.assertEqual(len(found), places_module.NAME_MAX)
        self.assertTrue(found.startswith("Ort mit Umbruch xxx"), found)
        self.assertEqual(places_module.name_in({"address": {"city": 5}}, "de"), "5")
        self.assertEqual(places_module.name_in({"address": {}}, "de"), "")


class StoredAnswersTest(PlacesCase):
    """Values of the file that tell nothing."""

    worker: ClassVar[bool] = False

    def test_stored_values_that_tell_nothing_are_asked_again(self) -> None:
        """An empty name is what earlier versions kept for any answer without an address."""
        self.store.parent.mkdir()
        stored = {"1.00,0.00": "", "2.00,0.00": 5, "3.00,0.00": 1e300, "4.00,0.00": True}
        self.store.write_text(json.dumps({**stored, "5.00,0.00": None, "6.00,0.00": ["x"]}))
        places = self.new_places()
        for number in range(1, 7):
            self.assertEqual(places.name_for(float(number), 0.0), "")
        self.assertEqual(len(places._waiting), 6)


if __name__ == "__main__":
    unittest.main()
