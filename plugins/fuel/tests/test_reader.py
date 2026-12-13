"""Reading the answer of Tankerkönig: what is usable is tidied, everything else is left out."""

from __future__ import annotations

from typing import Any

from plugins.fuel import tankerkoenig
from plugins.fuel.tests import support
from plugins.fuel.tests.support import KEY, entry, station_id


class ReaderTest(support.FuelCase):
    """`stations` trusts no field of the source."""

    def read(self, entries: list[Any], radius_km: float = 5) -> list[dict[str, Any]]:
        self.net.answer = support.listing(entries)
        return tankerkoenig.stations(52.52, 13.405, radius_km, KEY)

    def read_one(self, **fields: Any) -> dict[str, Any] | None:
        found = self.read([entry(1, **fields)])
        return found[0] if found else None

    def test_stations_come_nearest_first_whatever_the_source_sends(self) -> None:
        found = self.read([entry(3), entry(1), entry(2)])
        self.assertEqual([station["distance_km"] for station in found], [0.1, 0.2, 0.3])

    def test_entries_that_are_no_stations_are_left_out(self) -> None:
        found = self.read([None, 3, "x", [], {}, entry(1), {"id": station_id(2)}])
        self.assertEqual([station["id"] for station in found], [station_id(1)])

    def test_station_listed_twice_counts_once(self) -> None:
        self.assertEqual(len(self.read([entry(1), entry(1, dist=0.4)])), 1)

    def test_ids_must_have_the_form_of_the_source(self) -> None:
        for identifier in (None, 7, "", "abc", station_id(1) + "0", "../" + station_id(1)[3:]):
            with self.subTest(identifier=identifier):
                self.assertIsNone(self.read_one(id=identifier))
        upper = station_id(1).replace("0000-4000", "ABCD-4000")
        found = self.read_one(id=upper)
        self.assertEqual(found and found["id"], upper.lower())

    def test_prices_outside_the_believable_range_are_no_prices(self) -> None:
        odd: tuple[Any, ...] = (None, False, True, 0, 0.499, 5.001, -1.5, "1.759", [1.7], 1e999)
        for price in odd:
            with self.subTest(price=price):
                found = self.read_one(e5=price)
                self.assertEqual(found and (found["e5"], found["e10"]), (None, 1.699))
        found = self.read_one(e5=0.5, e10=5, diesel=1.65949)
        self.assertEqual(found and (found["e5"], found["e10"], found["diesel"]), (0.5, 5.0, 1.659))

    def test_station_without_any_price_is_left_out(self) -> None:
        self.assertIsNone(self.read_one(e5=None, e10=False, diesel="x"))
        self.assertEqual(self.read([{**entry(1), "e5": None, "e10": None, "diesel": 9}]), [])

    def test_distance_must_fit_the_radius(self) -> None:
        for distance in (None, "0.8", -0.1, 6.01, True, float("inf")):
            with self.subTest(distance=distance):
                self.assertIsNone(self.read_one(dist=distance))
        found = self.read_one(dist=5.904)
        self.assertEqual(found and found["distance_km"], 5.9)

    def test_open_must_be_said_clearly(self) -> None:
        for is_open in (None, 1, "true"):
            with self.subTest(is_open=is_open):
                self.assertIsNone(self.read_one(isOpen=is_open))

    def test_texts_are_tidied_and_shortened(self) -> None:
        found = (
            self.read_one(
                name="  FREIE\tTANKSTELLE\n am   JET-Hof \x00",
                brand="  JET ",
                street="LANGE STR.",
                houseNumber=" 4 B ",
                place="BAD BEISPIEL",
            )
            or {}
        )
        self.assertEqual(found["name"], "Freie Tankstelle am JET-Hof")
        self.assertEqual((found["brand"], found["street"]), ("JET", "Lange Str. 4 B"))
        self.assertEqual(found["place"], "Bad Beispiel")
        long = self.read_one(name="n" * 500, brand="b" * 500, street="s" * 500, place="p" * 500)
        long = long or {}
        lengths = [len(long[key]) for key in ("name", "brand", "street", "place")]
        self.assertEqual(lengths, [60, 30, 80, 60])

    def test_texts_of_another_type_become_empty(self) -> None:
        found = self.read_one(name=7, brand=None, street=["x"], houseNumber=12, place={}) or {}
        texts = [found[key] for key in ("name", "brand", "street", "place")]
        self.assertEqual(texts, ["", "", "", ""])

    def test_post_code_has_five_digits_or_is_empty(self) -> None:
        cases: tuple[tuple[Any, str], ...] = ((10115, "10115"), (1067, "01067"), ("04109", "04109"))
        cases += ((None, ""), (123, ""), (123456, ""), ("1011a", ""), (True, ""), (10115.0, ""))
        for value, expected in cases:
            with self.subTest(value=value):
                found = self.read_one(postCode=value)
                self.assertEqual(found and found["post_code"], expected)

    def test_no_more_entries_are_read_than_a_radius_can_hold(self) -> None:
        many = [entry(number, dist=1) for number in range(1, 2100)]
        self.assertEqual(len(self.read(many)), 2000)

    def test_refusal_carries_the_message_without_the_key(self) -> None:
        self.net.answer = b'{"ok": false, "message": "kein Zugriff mit testkey"}'
        with self.assertRaises(tankerkoenig.RefusedError) as raised:
            tankerkoenig.stations(52.52, 13.405, 5, KEY)
        self.assertEqual(raised.exception.reason, "kein Zugriff mit …")

    def test_key_at_the_cut_of_the_message_is_replaced_whole(self) -> None:
        # The source may put the key where the message is shortened: no beginning of it stays.
        cut = tankerkoenig.MESSAGE_LENGTH - 3
        message = "x" * cut + " " + KEY + " Ende"
        self.net.answer = ('{"ok": false, "message": "' + message + '"}').encode()
        with self.assertRaises(tankerkoenig.RefusedError) as raised:
            tankerkoenig.stations(52.52, 13.405, 5, KEY)
        self.assertEqual(raised.exception.reason.strip(), "x" * cut + " …")

    def test_key_is_quoted_in_the_address(self) -> None:
        with self.assertRaises(tankerkoenig.RefusedError):  # the stand-in knows one key only
            tankerkoenig.stations(52.52, 13.405, 2.5, "a&b=c/d")
        end = "&rad=2.5&sort=dist&type=all&apikey=a%26b%3Dc%2Fd"
        self.assertTrue(self.net.requests[0].endswith(end))
