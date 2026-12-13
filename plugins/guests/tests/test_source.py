"""The data part of the guests plugin: shape of `data`, setup, the password, the starter."""

from __future__ import annotations

import contextlib
import io
import json
import re
from pathlib import Path
from typing import Any
from unittest import mock

from plugins.guests import source, wifi
from service.tests import qr_reading as reading
from tests.lib.plugin_testing import SourceCase, run_in_starter

PLUGIN = Path(__file__).parent.parent
NAME = "Gaeste-Beispiel"
PASSWORD = "sonne-mond-sterne"  # noqa: S105 - invented, like the network
SPECIAL = "a:b,c\\d;e"
DIGITS = "0123456789"
EIGHT_DIGITS = "12345678"
DESCRIPTION = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))


class GuestsCase(SourceCase):
    """Base: an invented guest network with a password, as plugin.json would default the rest."""

    SOURCE = source
    SETTINGS = {  # noqa: RUF012 - read only
        "ssid": NAME,
        "security": "wpa",
        "password": PASSWORD,
        "hidden": False,
        "greeting": "",
        "show_password": False,
    }

    def data(self, **settings: Any) -> dict[str, Any]:
        data: dict[str, Any] = self.fetch(settings=settings)["data"]
        return data

    def said(self, **settings: Any) -> str:
        """Return the text a phone reads from the code of these settings."""
        read = reading.read(self.data(**settings)["qr"]["rows"])
        self.assertTrue(read.sound)
        return read.content.decode("utf-8")


class Shape(GuestsCase):
    """`data` has exactly the fields of the README."""

    def test_complete_shape(self) -> None:
        result = self.fetch()
        self.assertEqual(set(result), {"data"}, "no next run: only a change calls again")
        data = result["data"]
        self.assertEqual(set(data), {"wifi", "qr", "tricky"})
        network = {"ssid": NAME, "security": "wpa", "hidden": False, "password": None}
        self.assertEqual(data["wifi"], network)
        drawn = data["qr"]
        self.assertEqual((drawn["version"], drawn["level"], drawn["size"]), (4, "M", 33))
        self.assertEqual(len(drawn["rows"]), 33)
        self.assertTrue(all(re.fullmatch("[01]{33}", row) for row in drawn["rows"]))
        self.assertIs(data["tricky"], False)
        self.assertLess(len(json.dumps(data)), 2000)
        self.assertEqual(self.network.requests, [], "the plugin asks nobody")

    def test_examples_of_the_display_have_the_same_fields(self) -> None:
        data = self.data()
        paths = sorted((PLUGIN / "tests/data").glob("*.json"))
        self.assertTrue(paths, "the display has examples to compare")
        for path in paths:
            example = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(example), set(data), path.name)
            self.assertEqual(set(example["wifi"]), set(data["wifi"]), path.name)
            self.assertEqual(set(example["qr"]), set(data["qr"]), path.name)
        example = json.loads((PLUGIN / "tests/data/example.json").read_text(encoding="utf-8"))
        self.assertEqual(example, data, "the example is what the data part makes of its request")

    def test_the_same_settings_give_the_same_code(self) -> None:
        self.assertEqual(self.data(), self.data())
        self.assertNotEqual(self.data()["qr"]["rows"], self.data(ssid="Gaeste-Zwei")["qr"]["rows"])

    def test_the_largest_code_stays_far_below_the_limit_of_data(self) -> None:
        data = self.data(ssid=";" * 32, password="\\" * 63, hidden=True, show_password=True)
        self.assertEqual((data["qr"]["version"], data["qr"]["size"]), (11, 61))
        self.assertLess(len(json.dumps(data)), 8000)


class Code(GuestsCase):
    """What the code says."""

    def test_secured_hidden_and_open(self) -> None:
        self.assertEqual(self.said(), f"WIFI:T:WPA;S:{NAME};P:{PASSWORD};;")
        self.assertEqual(self.said(hidden=True), f"WIFI:T:WPA;S:{NAME};P:{PASSWORD};H:true;;")
        self.assertEqual(self.said(security="nopass"), f"WIFI:T:nopass;S:{NAME};;")
        open_network = self.data(security="nopass", password="")["wifi"]
        self.assertEqual((open_network["security"], open_network["password"]), ("nopass", None))

    def test_an_open_network_ignores_a_password_that_is_still_stored(self) -> None:
        data = self.data(security="nopass", show_password=True)
        self.assertNotIn(PASSWORD, json.dumps(data))
        self.assertNotIn(PASSWORD, self.said(security="nopass"))

    def test_special_characters_umlauts_and_digits(self) -> None:
        said = self.said(ssid='Ga;st "1"', password=SPECIAL)
        self.assertEqual(said, 'WIFI:T:WPA;S:Ga\\;st \\"1\\";P:a\\:b\\,c\\\\d\\;e;;')
        self.assertEqual(self.said(ssid="Gäste ☕"), f"WIFI:T:WPA;S:Gäste ☕;P:{PASSWORD};;")
        self.assertEqual(self.said(password=DIGITS), f'WIFI:T:WPA;S:{NAME};P:"0123456789";;')
        self.assertEqual(
            self.said(ssid="x", password="p" * 63), "WIFI:T:WPA;S:x;P:" + "p" * 63 + ";;"
        )

    def test_tricky_says_when_phones_may_disagree(self) -> None:
        for settings in ({"ssid": "Gäste"}, {"password": "12345678"}, {"password": "semi;colon"}):
            self.assertIs(self.data(**settings)["tricky"], True, settings)
        self.assertIs(self.data(security="nopass", password=EIGHT_DIGITS)["tricky"], False)

    def test_odd_values_of_switches_count_as_off(self) -> None:
        for odd in (None, "true", 1, "yes"):
            data = self.data(hidden=odd, show_password=odd)
            self.assertEqual((data["wifi"]["hidden"], data["wifi"]["password"]), (False, None))


class Setup(GuestsCase):
    """Without what a code needs the plugin says a sentence and makes none."""

    def test_no_name(self) -> None:
        for missing in ("", None, 5, ["Gast"]):
            self.assertEqual(self.fetch(settings={"ssid": missing}), {"setup": "name"})

    def test_no_password_for_a_secured_network(self) -> None:
        for missing in ("", None, 12345678):
            self.assertEqual(self.fetch(settings={"password": missing}), {"setup": "password"})
        self.assertIn("data", self.fetch(settings={"password": "", "security": "nopass"}))

    def test_a_name_longer_than_32_bytes(self) -> None:
        self.assertIn("data", self.fetch(settings={"ssid": "n" * 32}))
        self.assertIn("data", self.fetch(settings={"ssid": "ä" * 16}))
        for long in ("n" * 33, "ä" * 17, "☕" * 11):
            self.assertEqual(self.fetch(settings={"ssid": long}), {"setup": "name_length"})

    def test_a_password_that_is_none(self) -> None:
        for bad in ("1234567", "x" * 64, "passwört", "line\nbreak"):
            self.assertEqual(self.fetch(settings={"password": bad}), {"setup": "password_form"})

    def test_more_than_a_code_holds_gives_a_sentence_not_a_cut_code(self) -> None:
        # The limits above keep every text within a code. Were a name allowed to be longer,
        # the data part would still say so instead of failing.
        with mock.patch.object(wifi, "MAX_NAME_BYTES", 300):
            self.assertIn("data", self.fetch(settings={"ssid": "n" * 200}))
            setup = self.fetch(settings={"ssid": "n" * 250})["setup"]
        self.assertEqual(setup, "too_long")

    def test_every_key_has_its_sentence_in_the_description(self) -> None:
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        keys = {"name", "name_length", "password", "password_form", "too_long"}
        self.assertEqual(set(description["messages"]), keys)
        for texts in description["messages"].values():
            self.assertEqual(set(texts), {"de", "en", "es", "it", "fr", "ar"})

    def test_the_setting_allows_what_the_data_part_accepts(self) -> None:
        patterns = {entry["key"]: entry.get("pattern") for entry in DESCRIPTION["settings"]}
        self.assertEqual(patterns["password"], f"({wifi.PASSWORD.pattern})?")
        self.assertIsNotNone(re.fullmatch(patterns["ssid"], "n" * wifi.MAX_NAME_BYTES))
        self.assertIsNone(re.fullmatch(patterns["ssid"], "n" * (wifi.MAX_NAME_BYTES + 1)))


class Secret(GuestsCase):
    """The password leaves the data part only as the code, and as text if the user asks."""

    def test_data_holds_the_password_as_text_only_when_asked(self) -> None:
        self.assertNotIn(PASSWORD, json.dumps(self.data()))
        shown = self.data(show_password=True)
        self.assertEqual(shown["wifi"]["password"], PASSWORD)
        self.assertEqual(shown["qr"], self.data()["qr"], "the code is the same")

    def test_nothing_is_printed(self) -> None:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            self.fetch(settings={"show_password": True})
            self.fetch(settings={"password": "short"})
        self.assertEqual(printed.getvalue(), "", "what a data part prints lands in the log")

    def test_the_description_declares_what_the_code_reveals(self) -> None:
        self.assertEqual(DESCRIPTION["reveals"], ["password"])
        kinds = {entry["key"]: entry["type"] for entry in DESCRIPTION["settings"]}
        self.assertEqual(kinds["password"], "secret")
        self.assertEqual((DESCRIPTION["network"], "interval_s" in DESCRIPTION), ([], False))
        only_display = {
            entry["key"] for entry in DESCRIPTION["settings"] if entry.get("display_only")
        }
        self.assertEqual(only_display, {"greeting"}, "show_password changes data: it is not")


class InTheStarter(GuestsCase):
    """Once through the real starter of the service: own process, limits, no network."""

    def test_fetch_runs_as_the_service_runs_it(self) -> None:
        outcome = run_in_starter(PLUGIN, {"settings": self.SETTINGS, "context": {}})
        self.assertEqual(outcome.error, "")
        self.assertEqual((outcome.result or {})["data"], self.data())
        without = run_in_starter(PLUGIN, {"settings": {**self.SETTINGS, "ssid": ""}, "context": {}})
        self.assertIn("setup", without.result or {})
