"""A damaged file of what the user chose is kept aside and reported, never overwritten."""

from __future__ import annotations

import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from typing import Any, Callable
from unittest import mock

from service.frame_service import card_files, files, script_support
from service.frame_service.document_store import Document, DocumentStore
from service.frame_service.paths import Paths
from service.frame_service.write_window import WriteWindow
from service.tests.api_support import ApiCase
from tests.lib.temp import temp_dir

DAMAGED = '{"core": {"interval_s": 12},}'  # one comma too many, as by hand


def with_defaults(document: Document) -> Document:
    """Shape of the test documents: `core` is always there."""
    return {"core": {"interval_s": 30, **document.get("core", {})}}


def interval(seconds: int) -> Callable[[Document], Document]:
    """Return a change that sets the interval."""
    return lambda _document: {"core": {"interval_s": seconds}}


class DocumentCase(unittest.TestCase):
    """A document store on a file of its own."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.path = self.folder / "settings.json"
        self.output = io.StringIO()
        redirect = contextlib.redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def store(self) -> DocumentStore:
        return DocumentStore(self.path, WriteWindow(active=False), 0o600, with_defaults)

    def kept(self) -> list[Path]:
        return sorted(self.folder.glob("settings.json.damaged-*"))


class DamagedDocumentTest(DocumentCase):
    """Only a missing file counts as empty."""

    def test_missing_file_is_empty_and_not_damaged(self) -> None:
        store = self.store()
        self.assertEqual(store.get(), {"core": {"interval_s": 30}})
        self.assertEqual(store.damaged(), "")
        store.change(interval(5))
        self.assertEqual(self.kept(), [])

    def test_damaged_file_is_kept_aside_before_the_first_change(self) -> None:
        self.path.write_text(DAMAGED)
        store = self.store()
        self.assertEqual(store.get(), {"core": {"interval_s": 30}}, "the defaults apply")
        self.assertEqual(store.damaged(), "settings.json")
        self.assertEqual(self.path.read_text(), DAMAGED, "reading changes nothing")
        store.change(interval(5))
        [kept] = self.kept()
        self.assertEqual(kept.read_text(), DAMAGED, "what it held can be rescued by hand")
        self.assertEqual(json.loads(self.path.read_text()), {"core": {"interval_s": 5}})
        self.assertEqual(store.damaged(), kept.name)
        store.change(interval(6))
        self.assertEqual(self.kept(), [kept], "kept aside once")
        self.assertIn("settings.json is damaged", self.output.getvalue())
        self.assertIn(f"kept as {kept.name}", self.output.getvalue())

    def test_what_counts_as_damaged(self) -> None:
        for content in ("", "[1, 2]", '"text"', '{"core": '):
            self.path.write_text(content)
            self.assertEqual(self.store().damaged(), "settings.json", repr(content))
        self.path.write_bytes(b'{"core": {"name": "\xff"}}')
        self.assertEqual(self.store().damaged(), "settings.json", "no UTF-8")

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_file_that_cannot_be_read_is_damaged(self) -> None:
        self.path.write_text('{"core": {"interval_s": 12}}')
        self.path.chmod(0)
        self.assertEqual(self.store().damaged(), "settings.json")

    def test_nothing_is_written_if_it_cannot_be_kept_aside(self) -> None:
        self.path.write_text(DAMAGED)
        store = self.store()
        store.get()
        refused = mock.patch.object(Path, "rename", side_effect=PermissionError("read-only"))
        with refused, self.assertRaises(OSError):
            store.change(interval(5))
        self.assertEqual(self.path.read_text(), DAMAGED)
        self.assertEqual(store.get(), {"core": {"interval_s": 30}}, "the change did not happen")

    def test_read_json_document(self) -> None:
        self.assertEqual(files.read_json_document(self.path), {})
        self.path.write_text('{"a": 1}')
        self.assertEqual(files.read_json_document(self.path), {"a": 1})
        for damaged in ("[1]", '{"a": ' + "[" * 200_000):  # the second: nested too deeply
            self.path.write_text(damaged)
            self.assertIsNone(files.read_json_document(self.path))


class DamagedSecretsOfTheScriptTest(unittest.TestCase):
    """Storing the Wi-Fi file of a card keeps a damaged secrets file aside."""

    def test_damaged_secrets_are_kept(self) -> None:
        root = temp_dir(self)
        for name in ("data/configuration", "card"):
            (root / name).mkdir(parents=True)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(root)}):
            os.environ.pop("ALUDRA_DEVICE", None)
            paths = Paths.from_environment()
        paths.secrets_file.write_text('{"wifi": [')
        (root / "card" / card_files.WIFI[0]).write_text("ssid=Testnetz\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(script_support.store_wifi(paths, root / "card"))
        [kept] = paths.configuration.glob("secrets.json.damaged-*")
        self.assertEqual(kept.read_text(), '{"wifi": [')
        stored = json.loads(paths.secrets_file.read_text(encoding="utf-8"))
        self.assertEqual([network["ssid"] for network in stored["wifi"]], ["Testnetz"])


class DamagedSettingsOfTheServiceTest(ApiCase):
    """The running service names the damaged file in its state."""

    wait_for_sources = False  # the plugins of the test settings are gone with the settings

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Damage the settings by hand."""
        (data_dir / "data/configuration" / "settings.json").write_text(DAMAGED)

    def test_damaged_file_in_the_state(self) -> None:
        device: dict[str, Any] = self.state()["device"]
        self.assertEqual(device["damaged_files"], ["settings.json"])
        status, _ = self.post("/api/v2/settings", {"interval_s": 17})
        self.assertEqual(status, 200)
        names = self.state()["device"]["damaged_files"]
        self.assertRegex(names[0], r"^settings\.json\.damaged-\d{8}-\d{6}$")
        self.assertEqual(
            (self.stack.data_dir / "data/configuration" / names[0]).read_text(), DAMAGED
        )
        self.assertEqual(self.stored_settings()["core"]["interval_s"], 17)


if __name__ == "__main__":
    unittest.main()
