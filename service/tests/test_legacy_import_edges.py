"""The import of the first version at its edges, and as a command on a copy of a device."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service import journal, legacy_import
from service.frame_service.legacy_import import old_data
from service.frame_service.photos.cache import copy_name
from service.frame_service.write_window import WriteWindow
from service.tests import legacy_samples as samples
from service.tests.legacy_samples import ImportCase, read
from service.tests.test_legacy_import import CORE_OF_VERSION_1, PLUGINS_OF_VERSION_1, WIFI
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

EXPECTED_SETTINGS = ["secrets.json", "settings.json"]


class IncompleteDeviceTest(ImportCase):
    """Devices that lack one of the files or directories of the first version."""

    def test_a_device_that_never_wrote_its_settings_shows_what_version_1_began_with(self) -> None:
        for name in ("einstellungen.txt", "aktien.json"):
            (self.root / "etc" / name).unlink()
        self.run_import()
        settings = read(self.root / "etc/settings.json")
        switched_on = {name for name, entry in settings["plugins"].items() if entry["enabled"]}
        self.assertEqual(switched_on, {"clock", "weather"})
        self.assertEqual(settings["core"], {})
        self.assertEqual(read(self.root / "etc/secrets.json"), {"wifi": WIFI, "plugins": {}})

    def test_a_device_that_only_showed_a_card_keeps_the_copies_of_its_photos(self) -> None:
        """Version 1 made the directory of the uploads with the first upload only."""
        data = self.root / "data"
        for folder in ("fotos", "thumbs", "meta"):
            shutil.rmtree(data / folder)
        for copy in data.glob("cache/*-t.jpg"):
            copy.unlink()  # thumbnails exist of uploads only
        self.run_import()
        card = self.root / "card"
        expected = {
            copy_name(f"card:{name}", (card / name).stat(), variant)
            for name in samples.CARD
            for variant in ("", "k")
        }
        found = {path.name for path in (data / "cache").iterdir()}
        self.assertEqual(found & expected, expected)
        self.assertFalse((data / "photos").exists())
        self.assertFalse((data / old_data.CARD_MARKER).exists())

    def test_what_a_power_cut_left_behind_is_removed(self) -> None:
        report = self.run_import()
        self.assertEqual([name for name in samples.UNFINISHED if (self.root / name).exists()], [])
        self.assertIn("3 unfinished file(s) of an interrupted write removed", report)

    def test_a_file_that_is_no_json_counts_as_missing(self) -> None:
        (self.root / "etc/frame.json").write_text("{", encoding="utf-8")
        # Nested deeper than Python goes: no JSON to the import either, not a crash.
        deep = "[" * 100_000 + "]" * 100_000
        (self.root / "data/meta" / f"{samples.INTERNAL[1]}.json").write_text(deep, encoding="utf-8")
        self.run_import()
        settings = read(self.root / "etc/settings.json")
        self.assertEqual(settings["core"], CORE_OF_VERSION_1)
        self.assertEqual(settings["plugins"], PLUGINS_OF_VERSION_1)
        self.assertFalse((self.root / "etc/frame.json").exists())
        kept = [path.name for path in (self.root / "etc").glob("frame.json.damaged-*")]
        self.assertEqual(len(kept), 1, "set aside, not deleted: it may still be rescued")

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_file_that_cannot_be_read_stops_the_import_and_is_kept(self) -> None:
        """Taken for empty, it would be replaced by defaults and removed."""
        for name in ("einstellungen.txt", "wlan.txt"):
            with self.subTest(name):
                unreadable = self.root / "etc" / name
                unreadable.chmod(0)
                with self.assertRaises(PermissionError):
                    self.run_import()
                self.assertFalse((self.root / "etc/settings.json").exists())
                self.assertTrue(unreadable.exists())
                unreadable.chmod(0o600)
        self.run_import()
        self.assertEqual(read(self.root / "etc/settings.json")["core"], CORE_OF_VERSION_1)

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_failure_at_the_start_of_the_service_is_told_and_paced(self) -> None:
        (self.root / "etc/wlan.txt").chmod(0)
        self.addCleanup((self.root / "etc/wlan.txt").chmod, 0o600)
        with (
            mock.patch.object(legacy_import, "time") as clock,
            mock.patch.object(journal, "log") as told,
            self.assertRaises(PermissionError),
        ):
            legacy_import.run_at_start(self.paths, WriteWindow(False))
        clock.sleep.assert_called_once_with(legacy_import.RETRY_PAUSE_S)
        self.assertIn("the old files stay", told.call_args.args[0])
        self.assertFalse((self.root / "etc/settings.json").exists())


class DeviceOfTheRebuildOnlyTest(ImportCase):
    """A device that has `frame.json` but no settings file of the first version."""

    frame = True

    def test_no_widget_of_version_1_is_assumed(self) -> None:
        (self.root / "etc/einstellungen.txt").unlink()
        (self.root / "etc/aktien.json").unlink()
        self.run_import()
        settings = read(self.root / "etc/settings.json")
        self.assertEqual(settings["core"], samples.FRAME["core"])
        self.assertEqual(sorted(settings["plugins"]), ["clock", "departed", "news", "stocks"])
        self.assertEqual(settings["plugins"]["news"], samples.FRAME["plugins"]["news"])


class CommandTest(ImportCase):
    """`python3 -m frame_service.legacy_import` for the migration of a device."""

    frame = True

    def command(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        environment = {**os.environ, "PYTHONPATH": str(REPO / "service")}
        environment.pop("ALUDRA_TEST", None)
        command = [sys.executable, "-B", "-m", "frame_service.legacy_import", *arguments]
        return subprocess.run(command, capture_output=True, text=True, env=environment, check=False)

    def directories(self, root: Path | None = None) -> list[str]:
        named = {"configuration": "etc", "data": "data"}
        root = root or self.root
        chosen = [part for key, name in named.items() for part in (f"--{key}", str(root / name))]
        return [*chosen, "--card", str(self.root / "card")]

    def hard_link_copy(self) -> Path:
        """Return a copy of settings and data as `cp -al` makes it: every file a hard link."""
        copy = temp_dir(self)
        for folder in ("etc", "data"):
            for source in [self.root / folder, *sorted((self.root / folder).rglob("*"))]:
                target = copy / source.relative_to(self.root)
                if source.is_dir():
                    target.mkdir()
                else:
                    os.link(source, target)
        return copy

    def test_a_hard_link_copy_is_imported_and_the_original_stays_as_it_was(self) -> None:
        """Content, mode, owner, times and inode of every file of the device stay the same."""
        before = samples.identity(self.root)
        copy = self.hard_link_copy()
        done = self.command(*self.directories(copy), "--plugins", str(REPO / "plugins"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(samples.identity(self.root), before)
        self.assertEqual(sorted(p.name for p in (copy / "etc").iterdir()), EXPECTED_SETTINGS)
        for name in samples.INTERNAL:
            old, new = self.root / "data/fotos" / name, copy / "data/photos" / name
            self.assertEqual(new.stat().st_ino, old.stat().st_ino, "moved, not copied")
        linked = {path.stat().st_ino for path in (self.root / "data/cache").iterdir()}
        self.assertEqual({path.stat().st_ino for path in (copy / "data/cache").iterdir()}, linked)
        original = json.loads((self.root / "data/meta" / f"{samples.INTERNAL[0]}.json").read_text())
        self.assertEqual(original, samples.METADATA[samples.INTERNAL[0]])

    def test_named_directories(self) -> None:
        done = self.command(*self.directories(), "--plugins", str(REPO / "plugins"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("settings.json and secrets.json made from", done.stdout)
        self.assertEqual(read(self.root / "etc/settings.json")["order"], samples.FRAME["order"])
        again = self.command(*self.directories())
        self.assertEqual(
            (again.returncode, again.stdout), (0, "legacy import: nothing to import\n")
        )

    @unittest.skipIf(os.geteuid() == 0, "root writes into a read-only directory")
    def test_a_failure_is_reported_with_status_1(self) -> None:
        etc = self.root / "etc"
        etc.chmod(0o500)
        self.addCleanup(etc.chmod, 0o700)
        done = self.command(*self.directories())
        self.assertEqual(done.returncode, 1)
        self.assertIn("legacy import failed: ", done.stderr)
        self.assertTrue((etc / "einstellungen.txt").exists(), "nothing was removed")
