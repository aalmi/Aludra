"""Contract test of API version 2, second part: Wi-Fi, clock, photos in the device, device.

The routes for photos in the device, Wi-Fi, the clock and the actions of the device that were
added for the settings.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from service.tests.api_support import ApiCase
from tests.lib.waiting import wait_until

PASSWORD = "erfundenes-kennwort"  # noqa: S105 - invented
KNOWN = [
    {"ssid": "Heimnetz", "password": PASSWORD, "hidden": False, "last_connected": 1795600000},
    {"ssid": "Versteckt", "password": "", "hidden": True, "last_connected": 0},
]


class AdminCase(ApiCase):
    """Helpers shared by the tests of this file."""

    def assert_error(self, result: tuple[int, Any], status: int, code: str) -> None:
        self.assertEqual(result[0], status, result)
        self.assertEqual(set(result[1]), {"error"})
        self.assertEqual(result[1]["error"]["code"], code)
        self.assertTrue(result[1]["error"]["message"])

    def stored_wifi(self) -> list[dict[str, Any]]:
        wifi: list[dict[str, Any]] = self.stored_secrets()["wifi"]
        return wifi


class KnownNetworksCase(AdminCase):
    """A frame that knows two networks (the test machine has no Wi-Fi to get into)."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        secrets = data_dir / "data/configuration/secrets.json"
        document = json.loads(secrets.read_text(encoding="utf-8"))
        document["wifi"] = KNOWN
        secrets.write_text(json.dumps(document), encoding="utf-8")


class WifiTest(KnownNetworksCase):
    """Scan, the known networks in the state, connecting."""

    def test_scan_lists_networks(self) -> None:
        # Without a Wi-Fi adapter (the test machine) the list is empty. The fields of an
        # entry are checked in test_system_wifi.py and test_wifi_routes.py.
        self.assertEqual(self.get("/api/v2/wifi/networks")[:2], (200, {"networks": []}))

    def test_the_state_names_the_known_networks_without_passwords(self) -> None:
        wifi = self.state()["device"]["wifi"]
        expected = [
            {"ssid": "Heimnetz", "secured": True, "hidden": False, "last_connected": 1795600000,
             "current": False},
            {"ssid": "Versteckt", "secured": False, "hidden": True, "last_connected": None,
             "current": False},
        ]  # fmt: skip
        self.assertEqual(wifi["known"], expected)
        self.assertEqual((wifi["ssid"], wifi["connected"]), ("Heimnetz", False), "the last one")
        self.assertNotIn(PASSWORD, json.dumps(self.state()))

    def test_connecting_stores_nothing_until_the_connection_is_up(self) -> None:
        body = {"ssid": "Gastnetz", "password": "sommer-2026"}
        self.assertEqual(self.post("/api/v2/wifi", body), (200, {"ok": True}))
        hidden = {"ssid": "Laden", "password": "", "hidden": True}
        self.assertEqual(self.post("/api/v2/wifi", hidden), (200, {"ok": True}))
        self.assertEqual(self.stored_wifi(), KNOWN, "no connection came up on this machine")
        self.assertNotIn("sommer-2026", json.dumps(self.stored_settings()))

    def test_a_known_network_without_password(self) -> None:
        self.assertEqual(self.post("/api/v2/wifi", {"ssid": "Heimnetz"}), (200, {"ok": True}))
        body = {"ssid": "Versteckt", "password": None}
        self.assertEqual(self.post("/api/v2/wifi", body), (200, {"ok": True}))
        for unknown in ({"ssid": "Gastnetz"}, {"ssid": "heimnetz", "password": None}):
            self.assert_error(self.post("/api/v2/wifi", unknown), 400, "unknown_network")
        self.assertEqual(self.stored_wifi(), KNOWN)

    def test_unusable_credentials_change_nothing(self) -> None:
        bad_networks: tuple[dict[str, Any], ...] = (
            {}, {"ssid": ""}, {"ssid": 5}, {"ssid": "x" * 33}, {"ssid": "a\nb", "password": ""},
            {"ssid": "a", "password": 5}, {"ssid": "a", "password": "", "hidden": "ja"},
        )  # fmt: skip
        for bad in bad_networks:
            self.assert_error(self.post("/api/v2/wifi", bad), 400, "invalid_network")
        for password in ("kurz", "x" * 64, "ü" * 32):
            body = {"ssid": "Gastnetz", "password": password}
            self.assert_error(self.post("/api/v2/wifi", body), 400, "invalid_password")
        self.assertEqual(self.stored_wifi(), KNOWN)


class ForgetTest(KnownNetworksCase):
    """Forgetting one known network by its name."""

    def test_forget_removes_that_network_only(self) -> None:
        self.assertEqual(
            self.post("/api/v2/wifi/forget", {"ssid": "Heimnetz"}), (200, {"ok": True})
        )
        self.assertEqual(self.stored_wifi(), KNOWN[1:])
        wifi = self.state()["device"]["wifi"]
        self.assertEqual([network["ssid"] for network in wifi["known"]], ["Versteckt"])
        self.assertEqual(wifi["ssid"], "Versteckt")
        self.assert_error(
            self.post("/api/v2/wifi/forget", {"ssid": "Heimnetz"}), 400, "unknown_network"
        )
        for bad in ({}, {"ssid": None}, {"ssid": 5}):
            self.assert_error(self.post("/api/v2/wifi/forget", bad), 400, "invalid_network")
        self.assertEqual(
            self.post("/api/v2/wifi/forget", {"ssid": "Versteckt"}), (200, {"ok": True})
        )
        wifi = self.state()["device"]["wifi"]
        self.assertEqual((wifi["known"], wifi["ssid"], self.stored_wifi()), ([], None, []))


class ClockTest(AdminCase):
    """Setting the clock by hand."""

    def test_a_moment_is_accepted(self) -> None:
        body = {"local": "2026-06-24T10:09"}
        revision = self.quiet_revision()
        self.assertEqual(self.post("/api/v2/clock", body), (200, {"ok": True}))
        status, state, _ = self.get(f"/api/v2/state?since={revision}")
        self.assertEqual(status, 200, "whoever set the clock gets the state with the new time")
        self.assertIn("now", state["time"])

    def test_what_is_no_moment_is_refused(self) -> None:
        bad_values = ("", "2026-02-30T10:00", "2026-06-24T24:00", "1999-01-01T00:00", 1782288576)
        for bad in bad_values:
            self.assert_error(self.post("/api/v2/clock", {"local": bad}), 400, "invalid_time")
        self.assert_error(self.post("/api/v2/clock", {}), 400, "invalid_time")


class StoredPhotoTest(AdminCase):
    """Captions and deletion of the photos in the device."""

    def upload(self, name: str) -> None:
        photo = (self.stack.data_dir / "card/bild1.jpg").read_bytes()
        headers = {"Content-Type": "application/octet-stream"}
        path = f"/api/v2/photos?name={name}"
        status, _, data = self.client.request("POST", path, photo, headers)
        self.assertEqual(status, 200, data)

    def photos(self, source: str) -> list[dict[str, Any]]:
        listed: list[dict[str, Any]] = self.get("/api/v2/photos")[1]["photos"]
        return [photo for photo in listed if photo["source"] == source]

    def tearDown(self) -> None:
        self.post("/api/v2/photos/delete", {"all": True})

    def test_caption_by_id(self) -> None:
        self.upload("see.jpg")
        self.upload("berg.jpg")
        revision = self.state()["slideshow"]["photos"]["revision"]
        first, second = self.photos("internal")
        body: dict[str, Any] = {"ids": [first["id"]], "place": "Kiel", "date": "2024-05-06"}
        self.assertEqual(self.post("/api/v2/photos/caption", body), (200, {"captioned": 1}))
        first, second = self.photos("internal")
        self.assertEqual((first["place"], second["place"]), ("Kiel", None))
        self.assertIsInstance(first["taken"], int)
        self.assertGreater(self.state()["slideshow"]["photos"]["revision"], revision)
        both = [first["id"], second["id"]]
        body = {"ids": both, "place": "Bonn", "date": ""}
        self.assertEqual(self.post("/api/v2/photos/caption", body), (200, {"captioned": 2}))
        self.assertEqual([p["place"] for p in self.photos("internal")], ["Bonn", "Bonn"])
        self.assertEqual(
            self.post("/api/v2/photos/caption", {"ids": both}), (200, {"captioned": 2})
        )
        self.assertEqual([p["place"] for p in self.photos("internal")], [None, None])

    def test_caption_is_never_for_all_at_once(self) -> None:
        # Only the photos named get a caption. Deleting still knows `all`.
        self.upload("see.jpg")
        body = {"all": True, "place": "Bonn", "date": "2024-05-06"}
        self.assert_error(self.post("/api/v2/photos/caption", body), 400, "bad_request")
        self.assertEqual([p["place"] for p in self.photos("internal")], [None])

    def test_caption_with_null_leaves_that_part_as_each_photo_has_it(self) -> None:
        self.upload("see.jpg")
        self.upload("berg.jpg")
        first, second = self.photos("internal")
        for photo, place, date in ((first, "Kiel", "2024-05-06"), (second, "Bonn", "2023-01-02")):
            body: dict[str, Any] = {"ids": [photo["id"]], "place": place, "date": date}
            self.assertEqual(self.post("/api/v2/photos/caption", body), (200, {"captioned": 1}))
        self.assertEqual([p["day"] for p in self.photos("internal")], ["2024-05-06", "2023-01-02"])
        both = [first["id"], second["id"]]
        body = {"ids": both, "place": "Ostsee", "date": None}
        self.assertEqual(self.post("/api/v2/photos/caption", body), (200, {"captioned": 2}))
        captions = [(p["place"], p["day"]) for p in self.photos("internal")]
        self.assertEqual(captions, [("Ostsee", "2024-05-06"), ("Ostsee", "2023-01-02")])
        body = {"ids": both, "place": None, "date": ""}
        self.assertEqual(self.post("/api/v2/photos/caption", body), (200, {"captioned": 2}))
        captions = [(p["place"], p["day"]) for p in self.photos("internal")]
        self.assertEqual(captions, [("Ostsee", None), ("Ostsee", None)])

    def test_caption_leaves_the_card_alone(self) -> None:
        card = self.photos("card")[0]
        body = {"ids": [card["id"], "f" * 24], "place": "Kiel"}
        self.assertEqual(self.post("/api/v2/photos/caption", body), (200, {"captioned": 0}))
        self.assertIsNone(self.photos("card")[0]["place"])

    def test_caption_refusals(self) -> None:
        bad_captions: tuple[dict[str, Any], ...] = (
            {"place": 5},
            {"place": "x" * 81},
            {"place": "a\nb"},
            {"date": "06.05.2024"},
            {"date": "2024-02-30"},
            {"date": 20240506},
        )
        for bad in bad_captions:
            result = self.post("/api/v2/photos/caption", {"ids": [], **bad})
            self.assert_error(result, 400, "invalid_caption")
        for body in ({}, {"ids": "alle"}, {"ids": [5]}, {"ids": ["x" * 41]}):
            self.assert_error(self.post("/api/v2/photos/caption", body), 400, "bad_request")

    def test_delete_by_id_and_all(self) -> None:
        for name in ("eins.jpg", "zwei.jpg", "drei.jpg"):
            self.upload(name)
        before = self.state()["slideshow"]["photos"]
        self.assertEqual((before["count"], before["internal"]), (7, 3))
        chosen = self.photos("internal")[1]
        card = self.photos("card")[0]
        body = {"ids": [chosen["id"], card["id"], "f" * 24]}
        self.assertEqual(self.post("/api/v2/photos/delete", body), (200, {"deleted": 1}))
        left = self.photos("internal")
        self.assertEqual(len(left), 2)
        self.assertNotIn(chosen["id"][:16], [photo["id"][:16] for photo in left])
        self.assertEqual(len(self.photos("card")), 4)
        self.assertEqual(self.post("/api/v2/photos/delete", {"all": True}), (200, {"deleted": 2}))
        after = self.state()["slideshow"]["photos"]
        self.assertEqual((after["count"], after["internal"]), (4, 0))
        self.assertGreater(after["revision"], before["revision"])
        self.assert_error(self.post("/api/v2/photos/delete", {}), 400, "bad_request")
        self.assertIsInstance(self.state()["device"]["storage"]["free_mb"], int)


class DeviceActionTest(AdminCase):
    """The actions of POST /api/v2/device that the settings added."""

    def test_diagnosis_is_started_and_the_state_tells_how_it_ended(self) -> None:
        self.assertIsNone(self.state()["device"]["diagnosis"])
        self.assertEqual(self.post("/api/v2/device", {"action": "diagnosis"}), (200, {"ok": True}))
        # The test machine has no aludra-diagnosis: the way of the failure is what is seen.
        failed = wait_until(lambda: self.state()["device"]["diagnosis"] == "failed", timeout=10)
        self.assertTrue(failed, self.state()["device"])
        self.assertIn("run /usr/local/bin/aludra-diagnosis", self.stack.log())


class SecretTest(AdminCase):
    """A secret is set as text, shown as set or not, and cleared with ''."""

    def test_set_and_clear(self) -> None:
        self.post("/api/v2/plugins/stocks", {"settings": {"key": ""}})
        self.assertIs(self.plugin("stocks")["settings"]["key"], False)
        result = self.get("/api/v2/plugins/stocks/search?key=symbols&q=apple")[:2]
        self.assert_error(result, 422, "setup")
        self.assertTrue(wait_until(lambda: self.plugin("stocks")["status"] == "setup", timeout=10))
        self.assertTrue(self.plugin("stocks")["message"])
        status, state = self.post("/api/v2/plugins/stocks", {"settings": {"key": "neuer-wert"}})
        self.assertEqual(status, 200)
        self.assertNotIn("neuer-wert", json.dumps(state))
        self.assertIs(self.plugin("stocks")["settings"]["key"], True)
        result = self.post("/api/v2/plugins/stocks", {"settings": {"key": "mit leerzeichen"}})
        self.assert_error(result, 400, "invalid_setting")

    def test_clear_a_stored_one(self) -> None:
        """'' removes a stored secret ("Entfernen" on both surfaces), from the file as well."""
        self.post("/api/v2/plugins/stocks", {"settings": {"key": "alter-wert"}})
        self.assertIs(self.plugin("stocks")["settings"]["key"], True)
        status, _ = self.post("/api/v2/plugins/stocks", {"settings": {"key": ""}})
        self.assertEqual(status, 200)
        self.assertIs(self.plugin("stocks")["settings"]["key"], False)
        self.assertNotIn("alter-wert", json.dumps(self.stored_secrets()))
        self.assertNotIn("alter-wert", json.dumps(self.stored_settings()))
