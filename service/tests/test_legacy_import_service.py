"""A device of the first version after the first start of the service, seen through API version 2.

What the owner set up is still there (settings, plugins, captions, the pinned photo), and
no photo is shrunk again: the pictures come from the copies the first version made.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import io
import json
import os
import threading
import unittest
import zoneinfo
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.system import wifi
from service.tests import legacy_samples as samples
from service.tests.api_support import ApiCase
from service.tests.test_legacy_import import CORE_OF_VERSION_1, OLD_NAMES
from tests.lib.stack import TIME_ZONE, ServiceStack
from tests.lib.temp import temp_dir

PINNED = "card:Urlaub/bild2.jpg"
# Per kind of photo the sizes the first version had made copies (or thumbnails) for.
SIZES = {"card": ("full", "card"), "internal": ("card", "thumb")}


def files_of(directory: Path) -> list[int]:
    """Return the inodes of the files of a directory, sorted."""
    return sorted(path.stat().st_ino for path in directory.iterdir())


class ImportedDeviceTest(ApiCase):
    """The service started on the data of a device that ran version 1 and the rebuild."""

    copies: ClassVar[list[int]]

    @classmethod
    def setUpClass(cls) -> None:
        """Start the service on a device of the first version."""

        def device(root: Path) -> None:
            samples.build(root)
            cls.copies = files_of(root / "data/cache")

        cls.stack = ServiceStack(prepare=device, wait_for_sources=False)
        cls.addClassCleanup(cls._stop)
        cls.client = cls.stack.client

    def photos(self) -> list[dict[str, Any]]:
        """Return the photo list."""
        status, listing, _ = self.get("/api/v2/photos")
        self.assertEqual(status, 200)
        found: list[dict[str, Any]] = listing["photos"]
        return found

    def test_old_files_are_gone_and_the_new_ones_are_there(self) -> None:
        # The old files were moved onto the data area first and imported there.
        self.assertEqual(list((self.stack.data_dir / "etc").iterdir()), [])
        configuration = self.stack.data_dir / "data/configuration"
        names = sorted(path.name for path in configuration.iterdir())
        self.assertEqual(names, ["secrets.json", "settings.json"])
        self.assertEqual([name for name in OLD_NAMES if (configuration / name).exists()], [])
        self.assertIn("data area: einstellungen.txt moved", self.stack.log())
        self.assertIn("import of the first version: einstellungen.txt removed", self.stack.log())

    def test_settings(self) -> None:
        state = self.state()
        core = {**CORE_OF_VERSION_1, **samples.FRAME["core"]}
        kept = ("interval_s", "shuffle", "fit", "caption", "transition")
        self.assertEqual(
            {key: state["slideshow"][key] for key in kept}, {key: core[key] for key in kept}
        )
        device = state["device"]
        self.assertEqual((device["rotation"], device["brightness"]), (270, 60))
        night = {"enabled": True, "from": "22:30", "until": "06:15"}
        self.assertEqual(device["night_rest"], night)
        context = {"place": core["place"], "country": "AT", "language": "de", "night": night}
        context |= {"country_ask": False, "country_name": "Österreich", "country_paused": []}
        self.assertEqual(state["context"], context)
        self.assertEqual(state["layout"]["bar_side"], "left")
        self.assertEqual(state["layout"]["main"], "sky")
        place_names = {"enabled": False, "service": "https://names.example/reverse", "ask": False}
        self.assertEqual(state["slideshow"]["place_names"], place_names)

    def test_plugins(self) -> None:
        listed = self.state()["plugins"]
        plugins = {plugin["id"]: plugin for plugin in listed}
        expected = {"clock": True, "weather": True, "sky": True, "news": False}
        expected.update(stocks=True, waste=True)
        self.assertEqual({name: plugins[name]["enabled"] for name in expected}, expected)
        self.assertEqual([plugin["id"] for plugin in listed][:3], samples.FRAME["order"])
        news = plugins["news"]["settings"]
        # Version 1 chose no sources: the catalog of the plugin asks the user for them.
        self.assertEqual((news["sources"], news["category"]), ([], "sports"))
        stocks = plugins["stocks"]["settings"]
        self.assertEqual(stocks["symbols"], [{"value": "INIT", "label": "Initech"}])
        self.assertEqual(stocks["currency"], "usd")
        self.assertNotIn(samples.OLD_STOCKS["schluessel"], str(plugins["stocks"]))
        self.assertEqual(self.stored_settings()["plugins"]["stocks"]["allow"], {"place": False})
        street = {"value": "1001", "label": "Marktplatz"}
        self.assertEqual(plugins["waste"]["settings"]["street"], street)

    def test_captions(self) -> None:
        captioned, plain = self.photos()[:2]
        self.assertEqual((captioned["source"], captioned["place"]), ("internal", "Am See"))
        zone = zoneinfo.ZoneInfo(TIME_ZONE)
        by_hand = datetime.datetime.fromtimestamp(captioned["taken"], zone)
        self.assertEqual(by_hand.date(), datetime.date(2024, 5, 7))
        of_camera = datetime.datetime.fromtimestamp(plain["taken"], zone)
        self.assertEqual(of_camera.replace(tzinfo=None), datetime.datetime(2023, 12, 24, 18, 0))

    def test_pinned_photo(self) -> None:
        pinned = self.state()["slideshow"]["pinned"]
        self.assertEqual(pinned, self.photos()[-1]["id"])
        self.assertEqual(pinned[:16], hashlib.sha256(PINNED.encode()).hexdigest()[:16])

    def test_no_photo_is_shrunk_again(self) -> None:
        """Every picture comes from a copy the first version made: the cache keeps its files."""
        cache = self.stack.data_dir / "data/cache"
        self.assertEqual(files_of(cache), self.copies)
        for photo in self.photos():
            for size in SIZES[photo["source"]]:
                status, _, body = self.raw_get(f"/api/v2/photos/{photo['id']}/image?size={size}")
                self.assertEqual((status, body[:2]), (200, b"\xff\xd8"), (photo, size))
        self.assertEqual(files_of(cache), self.copies)


class WifiAfterImportTest(unittest.TestCase):
    """The Wi-Fi unit started without the credentials of the import or the move: it starts again."""

    def app(self, root: Path) -> tuple[App, list[tuple[str, ...]], threading.Event]:
        """Return the service on the data below `root`, and what it asks systemd for."""
        environment = mock.patch.dict(os.environ, {"ALUDRA_TEST": str(root)})
        with environment, contextlib.redirect_stdout(io.StringIO()):
            app = App(Paths.from_environment())
        asked: list[tuple[str, ...]] = []
        done = threading.Event()

        def control(*arguments: str) -> None:
            asked.append(arguments)
            done.set()

        app.manager.control = control  # type: ignore[method-assign]
        return app, asked, done

    def test_wifi_starts_again_after_an_import_and_only_then(self) -> None:
        root = temp_dir(self)
        samples.build(root)
        with mock.patch.object(wifi, "RECONNECT_DELAY_S", 0):
            app, asked, done = self.app(root)
            app.reconnect_after_import()
            self.assertTrue(done.wait(10))
            self.assertEqual(asked, [("restart", wifi.UNIT)])
            again, asked, done = self.app(root)
            again.reconnect_after_import()
            self.assertFalse(done.wait(0.3), "nothing was imported at the second start")

    def test_wifi_starts_again_after_the_move_onto_the_data_area(self) -> None:
        # A device of an older version whose unit aludra-data.service did not run.
        root = temp_dir(self)
        (root / "etc").mkdir()
        network = {"ssid": "Testnetz", "password": "geheim1234", "hidden": False}
        secrets = {"wifi": [{**network, "last_connected": 0}], "plugins": {}}
        (root / "etc/secrets.json").write_text(json.dumps(secrets), encoding="utf-8")
        with mock.patch.object(wifi, "RECONNECT_DELAY_S", 0):
            app, asked, done = self.app(root)
            app.reconnect_after_import()
            self.assertTrue(done.wait(10))
            self.assertEqual(asked, [("restart", wifi.UNIT)])
            again, asked, done = self.app(root)
            again.reconnect_after_import()
            self.assertFalse(done.wait(0.3), "nothing was moved at the second start")
