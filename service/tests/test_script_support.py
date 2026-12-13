"""What the shell scripts ask the package: rotation, known Wi-Fi names, storing a Wi-Fi file."""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import stat
import unittest
from typing import Any
from unittest import mock

from service.frame_service import card_files, script_support
from service.frame_service.device import DEFAULT_DEVICE
from service.frame_service.paths import Paths
from service.frame_service.system import boot_record
from tests.lib.temp import temp_dir

NETWORK, WORD = "Testnetz", "erfundenes-kennwort"
OTHER_SECRETS = {"plugins": {"sample": {"key": "kept"}}}
STORED = {"ssid": NETWORK, "password": WORD, "hidden": False, "last_connected": 0}


class ScriptSupportCase(unittest.TestCase):
    """A device in a temporary directory."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        for name in ("data/configuration", "card"):
            (self.root / name).mkdir(parents=True)
        patch = mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.root)})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("ALUDRA_DEVICE", None)
        self.paths = Paths.from_environment()

    def store(self, name: str, content: Any) -> None:
        """Write a JSON file of the configuration."""
        (self.root / "data/configuration" / name).write_text(json.dumps(content), encoding="utf-8")

    def secrets(self) -> dict[str, Any]:
        """Return the content of the secrets file."""
        content: dict[str, Any] = json.loads(self.paths.secrets_file.read_text(encoding="utf-8"))
        return content

    def ask(self, *arguments: str) -> tuple[int, str, str]:
        """Ask as a script does. Return (status, standard output, error output)."""
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = script_support.main(list(arguments))
        return status, output.getvalue(), errors.getvalue()


class RotationTest(ScriptSupportCase):
    """The rotation for pictures a script shows itself."""

    def device_with_rotation(self, rotation: int) -> Paths:
        """Return the paths of a device whose description names this rotation."""
        description = json.loads(
            (self.paths.devices / f"{DEFAULT_DEVICE}.json").read_text(encoding="utf-8")
        )
        description["display"]["default_rotation"] = rotation
        folder = temp_dir(self)
        (folder / f"{DEFAULT_DEVICE}.json").write_text(json.dumps(description), encoding="utf-8")
        return dataclasses.replace(self.paths, devices=folder)

    def test_without_a_stored_rotation_the_device_description_decides(self) -> None:
        for rotation in (0, 90, 180, 270):
            self.assertEqual(script_support.rotation(self.device_with_rotation(rotation)), rotation)

    def test_the_stored_rotation_wins(self) -> None:
        self.store("settings.json", {"core": {"rotation": 180}})
        self.assertEqual(script_support.rotation(self.device_with_rotation(90)), 180)
        self.assertEqual(self.ask("rotation"), (0, "180\n", ""))

    def test_a_stored_rotation_that_is_none_does_not_count(self) -> None:
        for stored in (45, "90", None, True):
            self.store("settings.json", {"core": {"rotation": stored}})
            self.assertEqual(script_support.rotation(self.device_with_rotation(270)), 270, stored)
        (self.root / "data/configuration/settings.json").write_text("{", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(script_support.rotation(self.device_with_rotation(270)), 270)


class WifiTest(ScriptSupportCase):
    """The names of the known networks, and adding the network of the Wi-Fi file of a card."""

    def test_names_of_the_known_networks_without_their_passwords(self) -> None:
        self.assertEqual(self.ask("wifi-names"), (0, "", ""))
        older = {"ssid": "Gastnetz", "password": WORD, "last_connected": 5}
        newer = {"ssid": "Küche 📷", "password": "", "last_connected": 9}
        self.store("secrets.json", {"wifi": [older, newer]})
        self.assertEqual(self.ask("wifi-names"), (0, "Küche 📷\nGastnetz\n", ""))

    def test_the_wifi_file_of_a_folder_is_stored(self) -> None:
        self.store("secrets.json", OTHER_SECRETS)
        card = self.root / "card"
        (card / card_files.WIFI[0]).write_text(
            f"﻿# my network\r\nssid = {NETWORK}\r\npassword={WORD}\r\n", encoding="utf-8"
        )
        self.assertEqual(
            self.ask("store-wifi", str(card), str(self.root / "data/configuration")), (0, "", "")
        )
        expected = {**OTHER_SECRETS, "wifi": [STORED]}
        self.assertEqual(self.secrets(), expected)
        self.assertEqual(stat.S_IMODE(self.paths.secrets_file.stat().st_mode), 0o600)

    def test_the_file_of_the_first_version_is_accepted(self) -> None:
        card = self.root / "card"
        (card / card_files.WIFI[1]).write_text(f"ssid={NETWORK}\npasswort={WORD}\n")
        target = self.root / "target/etc"
        self.assertEqual(self.ask("store-wifi", str(card), str(target))[0], 0)
        stored = json.loads((target / "secrets.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["wifi"], [STORED])
        self.assertFalse(self.paths.secrets_file.exists(), "only the named directory is written")

    def test_the_file_of_today_wins_over_the_one_of_the_first_version(self) -> None:
        card = self.root / "card"
        (card / card_files.WIFI[0]).write_text("ssid=Neues Netz\n")
        (card / card_files.WIFI[1]).write_text(f"ssid={NETWORK}\npasswort={WORD}\n")
        self.assertTrue(script_support.store_wifi(self.paths, card))
        expected = {"ssid": "Neues Netz", "password": "", "hidden": False, "last_connected": 0}
        self.assertEqual(self.secrets()["wifi"], [expected])

    def test_the_network_of_the_file_is_added_to_the_known_ones(self) -> None:
        home = {"ssid": "Heimnetz", "password": WORD, "hidden": False, "last_connected": 9}
        guests = {
            "ssid": NETWORK,
            "password": "altes-kennwort",
            "hidden": False,
            "last_connected": 5,
        }
        self.store("secrets.json", {**OTHER_SECRETS, "wifi": [home, guests]})
        card = self.root / "card"
        (card / card_files.WIFI[0]).write_text(f"ssid={NETWORK}\npassword={WORD}\nhidden=yes\n")
        self.assertTrue(script_support.store_wifi(self.paths, card))
        updated = {**guests, "password": WORD, "hidden": True}
        self.assertEqual(self.secrets(), {**OTHER_SECRETS, "wifi": [home, updated]})
        (card / card_files.WIFI[0]).write_text("ssid=Laden\n")
        self.assertTrue(script_support.store_wifi(self.paths, card))
        shop = {"ssid": "Laden", "password": "", "hidden": False, "last_connected": 0}
        self.assertEqual(self.secrets()["wifi"], [home, updated, shop])

    def test_a_folder_without_a_usable_wifi_file_changes_nothing(self) -> None:
        self.store("secrets.json", OTHER_SECRETS)
        before = self.paths.secrets_file.read_bytes()
        card = self.root / "card"
        arguments = ("store-wifi", str(card), str(self.root / "data/configuration"))
        self.assertEqual(self.ask(*arguments)[0], script_support.NO_WIFI_FILE)
        (card / card_files.WIFI[0]).write_text(f"password={WORD}\n")
        self.assertEqual(self.ask(*arguments)[0], script_support.NO_WIFI_FILE)
        self.assertEqual(self.paths.secrets_file.read_bytes(), before)


class BootRecordTest(ScriptSupportCase):
    """The diagnosis report lists the starts."""

    def record_start(self, previous_end: str) -> None:
        """Append a start to the boot record of the data area, as the service writes it."""
        start = boot_record.Start("run-1", 1_795_000_000, "0123456789ab", 42, previous_end, None)
        self.paths.data.mkdir(exist_ok=True)
        with (self.paths.data / boot_record.STARTS_FILE).open("a", encoding="utf-8") as file:
            file.write(start.line() + "\n")

    def test_starts_are_listed_one_per_line(self) -> None:
        self.assertEqual(self.ask("starts"), (0, "", ""))
        self.record_start(boot_record.UNEXPECTED)
        status, output, _ = self.ask("starts")
        self.assertEqual(status, 0)
        self.assertRegex(output, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4}  battery 42 %  ")
        self.assertTrue(output.endswith("before: unexpected  boot 01234567\n"), output)


class UsageTest(ScriptSupportCase):
    """Anything else is answered with the usage and status 2."""

    def test_unknown_questions(self) -> None:
        for arguments in ((), ("unknown",), ("rotation", "more"), ("store-wifi", "one")):
            status, output, errors = self.ask(*arguments)
            self.assertEqual((status, output), (script_support.USAGE, ""), arguments)
            self.assertIn("store-wifi <folder> <directory>", errors)
