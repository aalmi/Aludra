"""The text of the code: its three forms, escaped characters, quotation marks."""

from __future__ import annotations

import unittest

from plugins.guests import wifi


class Text(unittest.TestCase):
    """What a phone reads."""

    def test_the_three_forms(self) -> None:
        secured = wifi.text("Gaeste-Beispiel", "sonne-mond-sterne", False)
        self.assertEqual(secured, "WIFI:T:WPA;S:Gaeste-Beispiel;P:sonne-mond-sterne;;")
        hidden = wifi.text("Gaeste-Beispiel", "sonne-mond-sterne", True)
        self.assertEqual(hidden, "WIFI:T:WPA;S:Gaeste-Beispiel;P:sonne-mond-sterne;H:true;;")
        self.assertEqual(
            wifi.text("Gaeste-Beispiel", None, False), "WIFI:T:nopass;S:Gaeste-Beispiel;;"
        )
        self.assertEqual(wifi.text("Gast", None, True), "WIFI:T:nopass;S:Gast;H:true;;")

    def test_characters_that_would_end_a_field_get_a_backslash(self) -> None:
        self.assertEqual(wifi.field("a;b"), "a\\;b")
        self.assertEqual(wifi.field('a,b:c"d'), 'a\\,b\\:c\\"d')
        self.assertEqual(wifi.field("a\\b"), "a\\\\b")
        self.assertEqual(wifi.field("\\;"), "\\\\\\;", "the backslash itself first")
        self.assertEqual(wifi.field("a b-c_d.e!%"), "a b-c_d.e!%", "everything else stays")
        text = wifi.text('Ga;st,"net":\\', "p;a,s:w", False)
        self.assertEqual(text, 'WIFI:T:WPA;S:Ga\\;st\\,\\"net\\"\\:\\\\;P:p\\;a\\,s\\:w;;')

    def test_only_hexadecimal_digits_get_quotation_marks(self) -> None:
        self.assertEqual(wifi.field("12345678"), '"12345678"')
        self.assertEqual(wifi.field("cafeCAFE"), '"cafeCAFE"')
        self.assertEqual(wifi.field("cafe-1234"), "cafe-1234")
        self.assertEqual(wifi.field("12345678g"), "12345678g")
        self.assertEqual(wifi.text("1234", "00112233", False), 'WIFI:T:WPA;S:"1234";P:"00112233";;')

    def test_other_scripts_stay_as_they_are(self) -> None:
        text = wifi.text("Gäste bei Müllers", None, False)
        self.assertEqual(text, "WIFI:T:nopass;S:Gäste bei Müllers;;")
        self.assertEqual(len(text.encode("utf-8")), len(text) + 2)

    def test_what_counts_as_tricky(self) -> None:
        for plain in ("Gaeste-Beispiel", "sonne mond sterne!", "a_b.c%d"):
            self.assertFalse(wifi.is_tricky(plain), plain)
        for odd in ("a;b", "a:b", 'a"b', "a,b", "a\\b", "12345678", "Gäste", "café"):
            self.assertTrue(wifi.is_tricky(odd), odd)

    def test_the_form_of_a_passphrase(self) -> None:
        for good in ("12345678", "x" * 63, " ~ ~ ~ ~", 'a;b:c,d"e\\'):
            self.assertIsNotNone(wifi.PASSWORD.fullmatch(good), good)
        for bad in ("", "1234567", "x" * 64, "passwört", "tab\tinside"):
            self.assertIsNone(wifi.PASSWORD.fullmatch(bad), bad)
