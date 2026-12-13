"""The one-time import of a device of the first version: complete, repeatable, interruptible."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
from typing import Any, Callable
from unittest import mock

from service.frame_service import legacy_import
from service.frame_service.legacy_import import disk, old_data
from service.frame_service.photos.cache import copy_name
from service.frame_service.photos.library import PhotoLibrary
from service.tests import legacy_samples as samples
from service.tests.legacy_samples import ImportCase, read
from tests.lib import fixtures
from tests.lib.temp import temp_dir

OLD_NAMES = ("einstellungen.txt", "frame.json", "aktien.json", "wlan.txt")
PLACE = {"name": "Musterstadt", "lat": 50.1234, "lon": 8.5678}
CORE_OF_VERSION_1 = {
    "interval_s": 15,
    "shuffle": False,
    "fit": "cover",
    "transition": False,
    "rotation": 270,
    "brightness": 60,
    "night_enabled": True,
    "night_from": "22:30",
    "night_until": "06:15",
    "place": PLACE,
    "caption": False,
    "bar_side": "left",
    "main": "weather",
    "pinned_photo": "card:Urlaub/bild2.jpg",
}
STREET = {"value": "1001", "label": "Marktplatz"}
SHARES = [{"value": "ACME", "label": "Acme Corp."}, {"value": "GLOBX", "label": "Globex"}]
PLUGINS_OF_VERSION_1 = {
    "clock": {"enabled": False},
    "weather": {"enabled": True},
    "sky": {"enabled": True},
    "news": {
        "enabled": True,
        "settings": {"arabic": True, "category": "regional", "region": "nw"},
    },
    "stocks": {"enabled": True, "settings": {"currency": "usd", "symbols": SHARES}},
    "waste": {"enabled": True, "settings": {"street": STREET}},
}
# The one network of version 1 becomes the first known network, never connected yet.
WIFI = [
    {
        "ssid": samples.WIFI_NAME,
        "password": samples.WIFI_PASSWORD,
        "hidden": False,
        "last_connected": 0,
    }
]


class DeviceOfVersionOneTest(ImportCase):
    """A device that never ran anything but the first version."""

    def test_settings_and_secrets(self) -> None:
        report = self.run_import()
        etc = self.root / "etc"
        self.assertEqual(
            sorted(path.name for path in etc.iterdir()), ["secrets.json", "settings.json"]
        )
        settings = read(etc / "settings.json")
        self.assertEqual(settings["core"], CORE_OF_VERSION_1)
        self.assertEqual(settings["plugins"], PLUGINS_OF_VERSION_1)
        self.assertEqual(settings["order"], [])
        secrets = read(etc / "secrets.json")
        self.assertEqual(
            secrets, {"wifi": WIFI, "plugins": {"stocks": {"key": fixtures.STOCK_KEY}}}
        )
        modes = [(etc / name).stat().st_mode & 0o777 for name in ("settings.json", "secrets.json")]
        self.assertEqual(modes, [0o600, 0o600])
        self.assertNotIn(fixtures.STOCK_KEY, (etc / "settings.json").read_text())
        self.assertTrue(any("einstellungen.txt removed" in line for line in report), report)

    def test_data_directory(self) -> None:
        self.run_import()
        data = self.root / "data"
        names = sorted(path.name for path in data.iterdir())
        expected = ["cache", "incoming", "last-update", "meta", "photos", "place-names.json"]
        expected += ["place-requests.json", "plugin-kept", "thumbs", "update.log"]
        self.assertEqual(names, expected)
        self.assertEqual(
            sorted(p.name for p in (data / "photos").iterdir()), sorted(samples.INTERNAL)
        )
        self.assertEqual(read(data / "place-names.json"), samples.PLACE_NAMES)
        self.assertEqual(read(data / "place-requests.json"), samples.PLACE_REQUESTS)
        self.assertEqual(read(data / "plugin-kept/fuel.json"), samples.KEPT)
        self.assertEqual((data / "last-update").read_text(), samples.LAST_UPDATE)

    def test_captions_keep_their_content_under_the_keys_of_today(self) -> None:
        self.run_import()
        meta = self.root / "data/meta"
        captioned = {"taken": "2024:05:06 10:11", "lat": 52.52, "lon": 13.405}
        captioned.update(place="Am See", date="2024-05-07")
        self.assertEqual(read(meta / f"{samples.INTERNAL[0]}.json"), captioned)
        self.assertEqual(read(meta / f"{samples.INTERNAL[1]}.json"), {"taken": "2023:12:24 18:00"})

    def test_shrunk_copies_are_found_under_their_names_of_today(self) -> None:
        cache = self.root / "data/cache"
        before = {path.stat().st_ino for path in cache.iterdir()}
        self.run_import()
        library = PhotoLibrary(
            self.paths.internal_photos, self.paths.card, self.paths.card_version_file
        )
        expected = set()
        for photo in library.state().photos:
            variants = ("", "k") if photo[0] == "card" else ("k", "t")
            status = Path(photo[1]).stat()
            expected |= {copy_name(library.name(photo), status, variant) for variant in variants}
        self.assertEqual({path.name for path in cache.iterdir()}, expected)
        self.assertEqual({path.stat().st_ino for path in cache.iterdir()}, before, "same files")
        self.assertFalse((self.root / "data" / old_data.CARD_MARKER).exists())

    def test_second_run_changes_nothing(self) -> None:
        self.run_import()
        after = samples.snapshot(self.root)
        self.assertEqual(self.run_import(), [])
        self.assertEqual(samples.snapshot(self.root), after)

    def test_a_fresh_device_is_left_alone(self) -> None:
        fresh = temp_dir(self)
        self.assertEqual(self.run_import(fresh), [])
        self.assertEqual(list(fresh.iterdir()), [])


class DeviceOfTodayTest(ImportCase):
    """A device the rebuilt service ran on: `frame.json` holds the newer state."""

    frame = True

    def test_the_newer_file_wins_and_the_older_fills_in(self) -> None:
        self.run_import()
        settings = read(self.root / "etc/settings.json")
        core = {**CORE_OF_VERSION_1, **samples.FRAME["core"]}
        self.assertEqual(settings["core"], core)
        self.assertEqual(settings["order"], ["weather", "sky", "clock"])
        plugins = settings["plugins"]
        self.assertEqual(plugins["clock"], {"enabled": True}, "switched on later")
        self.assertEqual(plugins["weather"], {"enabled": True}, "only version 1 knows it")
        news = {"arabic": True, "category": "sports", "region": "by"}
        self.assertEqual(plugins["news"], {"enabled": False, "settings": news})
        shares = {"currency": "usd", "symbols": [{"value": "INIT", "label": "Initech"}]}
        stocks = {"enabled": True, "settings": shares, "allow": {"place": False}}
        self.assertEqual(plugins["stocks"], stocks)
        self.assertEqual(plugins["waste"], PLUGINS_OF_VERSION_1["waste"])
        self.assertEqual(plugins["departed"], {"enabled": True, "settings": {}})

    def test_secrets_leave_the_settings(self) -> None:
        self.run_import()
        secrets = read(self.root / "etc/secrets.json")
        hidden = {
            "stocks": {"key": "neuerer-" + fixtures.STOCK_KEY},
            "departed": {"token": samples.DEPARTED_TOKEN},
        }
        self.assertEqual(secrets, {"wifi": WIFI, "plugins": hidden})
        readable = (self.root / "etc/settings.json").read_text()
        for secret in (fixtures.STOCK_KEY, samples.DEPARTED_TOKEN, samples.WIFI_PASSWORD):
            self.assertNotIn(secret, readable)

    def test_an_interrupted_run_ends_like_an_uninterrupted_one(self) -> None:
        """Let the n-th change of the disk fail, for every n, then run again."""
        whole = temp_dir(self)
        samples.build(whole, self.frame)
        self.run_import(whole)
        expected = samples.snapshot(whole)
        steps = interruptions = 0
        while True:
            steps += 1
            root = temp_dir(self)
            samples.build(root, self.frame)
            with failing_at(steps) as failed, contextlib.suppress(OSError):
                self.run_import(root)
            if not failed():
                break
            interruptions += 1
            self.run_import(root)
            self.assertEqual(samples.snapshot(root), expected, f"interrupted at step {steps}")
        self.assertGreater(interruptions, 15, "every write, rename and removal was tried")


def failing_at(step: int) -> contextlib.AbstractContextManager[Callable[[], bool]]:
    """Make the `step`-th change of the disk fail. Yields a function telling whether it did."""
    count = 0

    def guarded(real: Callable[..., None]) -> Callable[..., None]:
        def change(*arguments: Any) -> None:
            nonlocal count
            count += 1
            if count >= step:
                raise OSError("power cut")
            real(*arguments)

        return change

    @contextlib.contextmanager
    def patched() -> Any:
        names = ("write", "rename", "remove", "remove_directory")
        with contextlib.ExitStack() as stack:
            for name in names:
                stack.enter_context(mock.patch.object(disk, name, guarded(getattr(disk, name))))
            yield lambda: count >= step

    return patched()


class CardLaterTest(ImportCase):
    """The card is not in when the import runs: its copies are renamed when it is read."""

    def test_copies_of_the_card_are_renamed_when_it_is_read(self) -> None:
        card, away = self.root / "card", self.root / "card-away"
        card.rename(away)
        card.mkdir()
        cache = self.root / "data/cache"
        before = {path.stat().st_ino for path in cache.iterdir()}
        report = self.run_import()
        marker = self.root / "data" / old_data.CARD_MARKER
        self.assertEqual(marker.read_text(), "/fotos\n")
        self.assertTrue(any("once it is read" in line for line in report))
        library = PhotoLibrary(self.paths.internal_photos, card, self.paths.card_version_file)
        legacy_import.finish_card(self.paths, library, self.window)
        self.assertTrue(marker.exists(), "an empty card settles nothing")
        card.rmdir()
        away.rename(card)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            legacy_import.finish_card(self.paths, library, self.window)
        self.assertIn("4 copies of the card renamed", output.getvalue())
        self.assertFalse(marker.exists())
        photo = ("card", str(card / "Urlaub/bild2.jpg"))
        copy = cache / copy_name(library.name(photo), Path(photo[1]).stat())
        self.assertTrue(copy.is_file())
        self.assertEqual({path.stat().st_ino for path in cache.iterdir()}, before)
