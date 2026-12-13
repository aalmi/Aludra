"""The secret store, and that a secret of a plugin never reaches the settings file."""

from __future__ import annotations

import json
import stat
import threading
import unittest
from typing import Any

from service.frame_service.document_store import DocumentStore, encoded
from service.frame_service.known_networks import Network
from service.tests import system_samples as samples
from service.tests.plugin_support import SETTINGS, ManagerRig, write_plugin
from tests.lib.temp import temp_dir

EMPTY: dict[str, Any] = {"wifi": [], "plugins": {}}
PASSWORD = "sommer-2026"  # noqa: S105 - invented
TOKEN = "s3cret"  # noqa: S105 - invented


class SecretStoreTest(unittest.TestCase):
    """Wi-Fi credentials and secrets of plugins in a file for root alone."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.file = self.folder / "data/configuration" / "secrets.json"
        self.store = samples.secret_store(self.folder)

    def write(self, content: object) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        text = content if isinstance(content, str) else json.dumps(content)
        self.file.write_text(text, encoding="utf-8")

    def test_sections_without_a_file(self) -> None:
        self.assertEqual(self.store.get(), EMPTY)
        self.assertEqual(self.store.wifi_networks(), [])
        self.assertEqual(self.store.of_plugin("stocks"), {})
        self.store.change_wifi_networks(lambda networks: networks)
        self.assertEqual(self.store.change(lambda _document: None), (EMPTY, EMPTY))
        self.assertFalse(self.file.exists(), "nothing changed, nothing written")

    def test_sections_of_a_damaged_file(self) -> None:
        # The layout with one network (`{"ssid", "password"}`) was never released: not read.
        single = {"wifi": {"ssid": "Heimnetz", "password": PASSWORD}}
        for content in ("{not json", "[1, 2]", {"wifi": "Heimnetz", "plugins": ["stocks"]}, single):
            self.write(content)
            self.assertEqual(samples.secret_store(self.folder).get(), EMPTY, content)
        wifi = [
            {"ssid": "Heimnetz", "password": 12345678, "hidden": "yes", "more": True},
            {"ssid": 5},
            "Gastnetz",
            {"ssid": "", "password": PASSWORD},
            {"ssid": "Heimnetz", "password": PASSWORD, "last_connected": 9},
            {"ssid": "Laden", "password": PASSWORD, "hidden": True, "last_connected": True},
        ]
        self.write({"wifi": wifi, "plugins": {"stocks": {"key": "k"}, "odd": "text"}, "other": 1})
        store = samples.secret_store(self.folder)
        expected = [Network("Heimnetz"), Network("Laden", PASSWORD, hidden=True)]
        self.assertEqual(store.wifi_networks(), expected, "the first of a name counts")
        self.assertEqual(store.get()["plugins"], {"stocks": {"key": "k"}})

    def test_credentials_are_written_for_root_only(self) -> None:
        network = Network("Heimnetz 5G", PASSWORD, hidden=True, last_connected=1795600000)
        self.store.change_wifi_networks(lambda _networks: [network])
        self.assertEqual(self.store.wifi_networks(), [network])
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        stored = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(stored, self.store.get())
        entry = {"ssid": "Heimnetz 5G", "password": PASSWORD, "hidden": True}
        self.assertEqual(stored["wifi"], [{**entry, "last_connected": 1795600000}])
        self.assertEqual(samples.secret_store(self.folder).wifi_networks(), [network])
        self.assertEqual([path.name for path in self.file.parent.glob(".*")], [])
        self.store.change_wifi_networks(lambda _networks: [])
        self.assertEqual(self.store.get(), EMPTY)
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)

    def test_a_file_that_was_readable_for_everyone_is_closed_by_the_next_change(self) -> None:
        self.write(EMPTY)
        self.file.chmod(0o644)
        self.store.change_wifi_networks(lambda _networks: [Network("Heimnetz", PASSWORD)])
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)

    def test_secrets_of_a_plugin(self) -> None:
        self.store.change(lambda document: document["plugins"].update(stocks={"key": "k"}))
        self.assertEqual(self.store.of_plugin("stocks"), {"key": "k"})
        self.store.of_plugin("stocks")["key"] = "other"
        self.assertEqual(self.store.of_plugin("stocks"), {"key": "k"}, "a copy is handed out")
        self.assertEqual(self.store.of_plugin("weather"), {})

    def test_listeners_hear_real_changes_only(self) -> None:
        heard: list[tuple[int, int]] = []
        self.store.subscribe(lambda old, new: heard.append((len(old["wifi"]), len(new["wifi"]))))
        self.store.change_wifi_networks(lambda _networks: [])
        self.assertEqual(heard, [])
        self.store.change_wifi_networks(lambda _networks: [Network("Heimnetz", PASSWORD)])
        self.store.change_wifi_networks(lambda _networks: [Network("Heimnetz", PASSWORD)])
        self.assertEqual(heard, [(0, 1)])


class DocumentStoreTest(unittest.TestCase):
    """What both stores are built on: one writer at a time, written completely or not at all."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.file = self.folder / "deep" / "etc" / "document.json"
        window = samples.open_window()
        self.store = DocumentStore(self.file, window, 0o640, lambda document: document)

    def test_stored_text(self) -> None:
        self.assertEqual(
            encoded({"b": "Küche", "a": [1]}), '{\n "a": [\n  1\n ],\n "b": "Küche"\n}\n'
        )
        self.store.change(lambda document: document.update(b="Küche", a=[1]))
        self.assertEqual(self.file.read_text(encoding="utf-8"), encoded({"a": [1], "b": "Küche"}))
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o640)

    def test_counting_threads(self) -> None:
        def one_more(document: dict[str, Any]) -> None:
            document["count"] = document.get("count", 0) + 1

        def count() -> None:
            for _ in range(50):
                self.store.change(one_more)

        threads = [threading.Thread(target=count) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(self.store.get(), {"count": 400})
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8")), {"count": 400})
        self.assertEqual([path.name for path in self.file.parent.glob(".*")], [])

    def test_failed_write_changes_nothing(self) -> None:
        self.store.change(lambda document: document.update(count=1))
        self.file.unlink()
        self.file.mkdir()  # a file cannot take the place of a directory
        heard: list[object] = []
        self.store.subscribe(lambda _old, new: heard.append(new))
        with self.assertRaises(OSError):
            self.store.change(lambda document: document.update(count=2))
        self.assertEqual((self.store.get(), heard), ({"count": 1}, []))
        self.assertEqual([path.name for path in self.file.parent.glob(".*")], [])


class PluginSecretTest(unittest.TestCase):
    """A setting of type `secret` goes to the secret store, every other one to the settings."""

    def setUp(self) -> None:
        self.rig = ManagerRig(self)
        write_plugin(self.rig.plugins, "beta", settings=SETTINGS)
        self.manager = self.rig.build()

    def settings_text(self) -> str:
        return self.rig.paths.settings_file.read_text(encoding="utf-8")

    def test_secret_is_stored_apart_and_handed_to_the_plugin(self) -> None:
        self.manager.configure({"beta": {"settings": {"token": TOKEN, "city": "Musterstadt"}}})
        self.assertNotIn(TOKEN, self.settings_text())
        self.assertNotIn("token", self.settings_text())
        chosen = self.rig.store.get()["plugins"]["beta"]
        self.assertEqual(chosen, {"settings": {"city": "Musterstadt"}})
        self.assertEqual(self.rig.secrets.get()["plugins"], {"beta": {"token": TOKEN}})
        secrets = self.rig.paths.secrets_file
        self.assertEqual(stat.S_IMODE(secrets.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.rig.paths.settings_file.stat().st_mode), 0o600)
        merged = self.manager.view("beta").settings
        self.assertEqual((merged["token"], merged["city"]), (TOKEN, "Musterstadt"))

    def test_secret_alone_and_cleared(self) -> None:
        self.manager.configure({"beta": {"settings": {"token": TOKEN}}})
        self.assertNotIn(TOKEN, self.settings_text())
        self.assertEqual(self.manager.view("beta").settings["token"], TOKEN)
        self.manager.configure({"beta": {"settings": {"token": ""}}})
        self.assertEqual(self.rig.secrets.of_plugin("beta"), {"token": ""})
        self.assertEqual(self.manager.view("beta").settings["token"], "")

    def test_a_text_that_became_a_secret_takes_the_new_value(self) -> None:
        # An update of the plugin made `token` a secret. The settings file still has the text.
        self.rig.store.change(
            lambda document: document["plugins"].update(beta={"settings": {"token": "old"}})
        )
        self.manager.configure({"beta": {"settings": {"token": TOKEN}}})
        self.assertEqual(self.manager.view("beta").settings["token"], TOKEN)
        self.manager.configure({"beta": {"settings": {"token": ""}}})
        self.assertEqual(self.manager.view("beta").settings["token"], "")

    def test_a_restart_finds_both_parts_again(self) -> None:
        self.manager.configure({"beta": {"settings": {"token": TOKEN, "city": "Musterstadt"}}})
        merged = self.rig.build().view("beta").settings
        self.assertEqual((merged["token"], merged["city"]), (TOKEN, "Musterstadt"))

    def test_a_refused_change_stores_no_secret(self) -> None:
        with self.assertRaises(ValueError):
            self.manager.configure({"beta": {"settings": {"token": TOKEN, "city": "x" * 201}}})
        self.assertFalse(self.rig.paths.secrets_file.exists())
        self.assertFalse(self.rig.paths.settings_file.exists())
